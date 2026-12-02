"""Worker de compressão de vídeo (WK-09, RF-08, RN-18), na fila `cpu`.

O original nunca é alterado: a saída vira uma NOVA mídia (`source_media_id` aponta para
a original) e o job concluído guarda em `result` o id da nova mídia e os tamanhos
antes/depois.
"""

from __future__ import annotations

import logging
from math import ceil
from typing import Any
from uuid import uuid4

from celery import Task
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select

from docflow.application.usage import QuotaService
from docflow.core.config import Settings
from docflow.domain.compression import (
    CompressionInputError,
    compressed_filename,
    profile_spec,
    validate_compression_source,
)
from docflow.domain.jobs import JobState, JobType
from docflow.domain.media import MediaMetadata, MediaValidationError
from docflow.domain.usage import QuotaAlert
from docflow.infra.compression import (
    FFmpegVideoCompressor,
    VideoCompressionCanceled,
    VideoCompressionError,
    VideoCompressionTimeout,
)
from docflow.infra.database.models import AuditLogModel, JobModel, MediaModel, UserModel
from docflow.infra.database.session import create_session_factory
from docflow.infra.media_probe import FFprobeMetadataExtractor
from docflow.infra.storage import S3ObjectStorage, StorageError
from docflow.tasks.jobs import (
    PRESIGNED_MEDIA_URL_TTL_SECONDS,
    _is_job_canceled,
    _mark_failed,
    _notify_job_result,
    _quota_service,
    _set_tenant_context,
    _update_progress,
)

logger = logging.getLogger("docflow.compression")
MAX_COMPRESSION_RETRIES = 2
# Faixas de progresso: preparo até 5%, FFmpeg de 5% a 90%, envio e registro até 100%.
FFMPEG_PROGRESS_START = 5
FFMPEG_PROGRESS_END = 90


def _settings_from_conf(app_config: Any) -> Settings:
    return Settings(
        database_url=str(app_config.docflow_database_url),
        storage_endpoint=app_config.docflow_storage_endpoint,
        storage_access_key=app_config.docflow_storage_access_key,
        storage_secret_key=app_config.docflow_storage_secret_key,
        storage_region=str(app_config.docflow_storage_region),
        storage_bucket_media_raw=str(app_config.docflow_storage_bucket_media_raw),
        ffprobe_binary=str(app_config.docflow_ffprobe_binary),
        ffprobe_timeout_seconds=float(app_config.docflow_ffprobe_timeout_seconds),
        ffmpeg_binary=str(app_config.docflow_ffmpeg_binary),
        compression_timeout_seconds=float(
            app_config.get("docflow_compression_timeout_seconds", 14_400)
        ),
        compression_threads=int(app_config.get("docflow_compression_threads", 2)),
    )


def _claim_job(
    self: Task,
    session_factory: Any,
    job_id: str,
    institution_id: str,
) -> tuple[str | None, str, dict[str, Any]]:
    """Marca o job como em processamento; devolve (status de saída antecipada, mídia, payload)."""
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job: JobModel | None = db.get(JobModel, job_id)
        if job is None or job.institution_id != institution_id:
            return "not_found", "", {}
        if job.state == JobState.CANCELED.value:
            return "canceled", "", {}
        if job.state == JobState.COMPLETED.value:
            return "completed", "", {}
        job.state = JobState.PROCESSING.value
        job.progress = 0
        job.error = None
        job.attempts = max(job.attempts, int(getattr(self.request, "retries", 0)) + 1)
        if job.type != JobType.VIDEO_COMPRESSION.value or job.resource_type != "MEDIA":
            db.commit()
            raise CompressionInputError(f"Tipo de job não suportado: {job.type}")
        media_id = job.resource_id
        payload = dict(job.payload or {})
        db.commit()
        return None, media_id, payload


def _persist_compression(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    source_media_id: str,
    output: dict[str, Any],
    metadata: MediaMetadata,
    quotas: QuotaService | None = None,
) -> tuple[str, JobModel | None, list[QuotaAlert]]:
    with session_factory() as db:
        _set_tenant_context(db, institution_id)
        job = db.scalar(
            select(JobModel)
            .where(JobModel.id == job_id, JobModel.institution_id == institution_id)
            .with_for_update()
        )
        if job is None:
            return "not_found", None, []
        if job.state == JobState.CANCELED.value:
            return "canceled", job, []
        if job.state == JobState.COMPLETED.value:
            return "completed", job, []
        source = db.get(MediaModel, source_media_id)
        if source is None or source.institution_id != institution_id:
            raise CompressionInputError("A mídia original foi excluída durante a compressão")
        user = db.get(UserModel, job.requested_by_id)
        if user is None or user.institution_id != institution_id:
            raise CompressionInputError("Usuário solicitante não encontrado")

        media = MediaModel(
            id=output["output_media_id"],
            institution_id=institution_id,
            author_id=user.id,
            original_filename=output["output_filename"],
            content_type=output["content_type"],
            size_bytes=output["output_size_bytes"],
            declared_duration_seconds=max(1, ceil(metadata.duration_seconds)),
            duration_seconds=metadata.duration_seconds,
            audio_codec=metadata.audio_codec,
            video_codec=metadata.video_codec,
            width=metadata.width,
            height=metadata.height,
            has_audio=metadata.has_audio,
            validation_error=None,
            storage_bucket=output["storage_bucket"],
            storage_key=output["storage_key"],
            # Não houve upload multipart do navegador: o worker gravou o arquivo.
            multipart_upload_id="",
            status="READY",
            source_media_id=source.id,
        )
        db.add(media)
        result = {
            "profile": output["profile"],
            "output_media_id": output["output_media_id"],
            "output_filename": output["output_filename"],
            "original_size_bytes": source.size_bytes,
            "output_size_bytes": output["output_size_bytes"],
        }
        db.add(
            AuditLogModel(
                institution_id=institution_id,
                user_id=user.id,
                action="media.compressed",
                resource_type="media",
                resource_id=media.id,
                details={"source_media_id": source.id, "job_id": job_id, **result},
            )
        )
        job.result = result
        job.state = JobState.COMPLETED.value
        job.progress = 100
        job.error = None
        # A compressão não tem cota (RN-16), mas a nova mídia ocupa armazenamento (BE-20).
        alerts = (
            quotas.record_media_stored(db, institution_id, media.id, media.size_bytes)
            if quotas is not None
            else []
        )
        db.commit()
        return "completed", job, alerts


def _delete_output(storage: S3ObjectStorage | None, bucket: str | None, key: str | None) -> None:
    if storage is None or bucket is None or key is None:
        return
    try:
        storage.delete_object(bucket=bucket, key=key)
    except StorageError:
        logger.exception("Falha ao remover a saída órfã da compressão %s", key)


def compress_video_impl(self: Task, job_id: str, institution_id: str) -> dict[str, Any]:
    settings = _settings_from_conf(self.app.conf)
    session_factory = create_session_factory(settings)
    retry_number = int(getattr(self.request, "retries", 0))
    storage: S3ObjectStorage | None = None
    output_bucket: str | None = None
    output_key: str | None = None

    def is_canceled() -> bool:
        return _is_job_canceled(session_factory, job_id, institution_id)

    try:
        early_status, media_id, payload = _claim_job(self, session_factory, job_id, institution_id)
        if early_status is not None:
            response: dict[str, Any] = {"job_id": job_id, "status": early_status}
            if early_status == "completed":
                response["progress"] = 100
            return response

        profile = payload.get("profile")
        if not isinstance(profile, str):
            raise CompressionInputError("O perfil de compressão do job é inválido")
        spec = profile_spec(profile)
        if (
            not settings.storage_endpoint
            or not settings.storage_access_key
            or not settings.storage_secret_key
        ):
            raise CompressionInputError("Storage S3 não configurado para compressão")

        with session_factory() as db:
            _set_tenant_context(db, institution_id)
            media: MediaModel | None = db.get(MediaModel, media_id)
            if media is None or media.institution_id != institution_id:
                raise CompressionInputError("A mídia de origem não está disponível")
            validate_compression_source(
                spec.profile,
                status=media.status,
                has_audio=media.has_audio,
                video_codec=media.video_codec,
            )
            bucket, key = media.storage_bucket, media.storage_key
            original_filename = media.original_filename
            duration_seconds = media.duration_seconds or float(media.declared_duration_seconds)

        if progress_result := _update_progress(self, session_factory, job_id, institution_id, 2):
            return {"job_id": job_id, "status": progress_result}

        storage = S3ObjectStorage(
            endpoint=settings.storage_endpoint,
            access_key=settings.storage_access_key,
            secret_key=settings.storage_secret_key,
            region=settings.storage_region,
        )
        media_url = storage.presign_object(
            bucket=bucket,
            key=key,
            expires_seconds=max(
                PRESIGNED_MEDIA_URL_TTL_SECONDS,
                int(settings.compression_timeout_seconds) + 900,
            ),
        )
        compressor = FFmpegVideoCompressor(
            settings.ffmpeg_binary,
            settings.compression_timeout_seconds,
            settings.compression_threads,
        )
        last_progress = [FFMPEG_PROGRESS_START]

        def on_progress(fraction: float) -> None:
            progress = FFMPEG_PROGRESS_START + int(
                fraction * (FFMPEG_PROGRESS_END - FFMPEG_PROGRESS_START)
            )
            if progress <= last_progress[0]:
                return
            last_progress[0] = progress
            if _update_progress(self, session_factory, job_id, institution_id, progress):
                raise VideoCompressionCanceled()

        output_media_id = str(uuid4())
        output_filename = compressed_filename(original_filename, spec.profile)
        with compressor.compress(
            media_url,
            spec.profile,
            duration_seconds=duration_seconds,
            is_canceled=is_canceled,
            on_progress=on_progress,
        ) as output_path:
            if is_canceled():
                return {"job_id": job_id, "status": "canceled"}
            try:
                metadata = FFprobeMetadataExtractor(
                    settings.ffprobe_binary,
                    settings.ffprobe_timeout_seconds,
                ).extract(str(output_path))
            except MediaValidationError as error:
                raise VideoCompressionError(
                    "O arquivo comprimido gerado não é uma mídia válida"
                ) from error
            # Prefixo próprio da nova mídia: excluí-la não toca no original.
            output_bucket = bucket
            output_key = f"{institution_id}/{output_media_id}/{output_filename}"
            output_size = storage.upload_file(
                bucket=output_bucket,
                key=output_key,
                path=output_path,
                content_type=spec.content_type,
            )

        if progress_result := _update_progress(self, session_factory, job_id, institution_id, 97):
            _delete_output(storage, output_bucket, output_key)
            return {"job_id": job_id, "status": progress_result}

        quotas = _quota_service(settings, session_factory)
        result_status, completed_job, quota_alerts = _persist_compression(
            session_factory,
            job_id,
            institution_id,
            media_id,
            {
                "profile": spec.profile.value,
                "output_media_id": output_media_id,
                "output_filename": output_filename,
                "output_size_bytes": output_size,
                "content_type": spec.content_type,
                "storage_bucket": output_bucket,
                "storage_key": output_key,
            },
            metadata,
            quotas=quotas,
        )
        quotas.notify(quota_alerts)
        if result_status != "completed" or completed_job is None:
            _delete_output(storage, output_bucket, output_key)
            return {"job_id": job_id, "status": result_status}
        if completed_job.result and completed_job.result.get("output_media_id") != output_media_id:
            # Outra execução concluiu antes: esta saída é redundante.
            _delete_output(storage, output_bucket, output_key)
        self.update_state(
            task_id=self.request.id,
            state="PROGRESS",
            meta={"job_id": job_id, "progress": 100},
        )
        _notify_job_result(settings, session_factory, completed_job, is_success=True)
        return {
            "job_id": job_id,
            "status": "completed",
            "progress": 100,
            "result": completed_job.result,
        }
    except VideoCompressionCanceled:
        _delete_output(storage, output_bucket, output_key)
        return {"job_id": job_id, "status": "canceled"}
    except Exception as exc:
        _delete_output(storage, output_bucket, output_key)
        if is_canceled():
            return {"job_id": job_id, "status": "canceled"}
        if isinstance(exc, SoftTimeLimitExceeded):
            exc = VideoCompressionTimeout("A compressão excedeu o tempo limite de processamento")
        if (
            isinstance(exc, CompressionInputError | VideoCompressionTimeout)
            or retry_number >= MAX_COMPRESSION_RETRIES
        ):
            failed_job = _mark_failed(
                session_factory,
                job_id,
                institution_id,
                exc,
                retry_number + 1,
            )
            if failed_job is None:
                return {"job_id": job_id, "status": "not_found"}
            if failed_job.state == JobState.CANCELED.value:
                return {"job_id": job_id, "status": "canceled"}
            _notify_job_result(settings, session_factory, failed_job, is_success=False)
            return {"job_id": job_id, "status": "failed", "error": str(exc)}

        with session_factory() as db:
            _set_tenant_context(db, institution_id)
            job = db.get(JobModel, job_id)
            if job is None or job.institution_id != institution_id:
                return {"job_id": job_id, "status": "not_found"}
            if job.state == JobState.CANCELED.value:
                return {"job_id": job_id, "status": "canceled"}
            job.state = JobState.QUEUED.value
            job.attempts = max(job.attempts, retry_number + 1)
            job.error = str(exc)[:2000]
            db.commit()
        countdown = min(30 * (2**retry_number), 600)
        raise self.retry(exc=exc, countdown=countdown) from exc
