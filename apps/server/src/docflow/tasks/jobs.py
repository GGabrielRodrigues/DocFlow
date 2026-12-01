from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

from celery import Task
from sqlalchemy import select

from docflow.application.email_service import EmailNotificationService
from docflow.core.config import Settings
from docflow.domain.jobs import JobState, JobType
from docflow.domain.ports.transcription import TranscriptionProvider
from docflow.domain.transcription import (
    TranscriptionInputError,
    TranscriptionRateLimitError,
    TranscriptionResult,
)
from docflow.infra.audio import (
    AudioNormalizationCanceled,
    FFmpegAudioNormalizer,
)
from docflow.infra.database.models import (
    JobModel,
    MediaModel,
    SpeakerModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.email.smtp import SMTPEmailSender
from docflow.infra.storage import S3ObjectStorage
from docflow.infra.transcription import create_transcription_provider

logger = logging.getLogger("docflow.jobs")
MAX_TRANSCRIPTION_RETRIES = 3
PRESIGNED_MEDIA_URL_TTL_SECONDS = 18_000


def _notify_job_result(
    settings: Settings,
    session_factory: Any,
    job: JobModel,
    is_success: bool,
) -> None:
    with session_factory() as db:
        user = db.get(UserModel, job.requested_by_id)
    if user is None:
        return
    try:
        service = EmailNotificationService(sender=SMTPEmailSender(settings))
        service.send_job_completed_sync(
            recipient_email=user.email,
            recipient_name=user.name,
            job_title=f"{job.resource_type} {job.resource_id}",
            job_type=job.type,
            status="Concluído" if is_success else "Falhou",
            is_success=is_success,
            error_message=None if is_success else job.error,
        )
    except Exception as exc:
        logger.warning(
            "Falha ao enviar notificação do job %s: %s",
            job.id,
            exc,
        )


def _is_job_canceled(session_factory: Any, job_id: str, institution_id: str) -> bool:
    with session_factory() as db:
        job: JobModel | None = db.get(JobModel, job_id)
        return (
            job is None
            or job.institution_id != institution_id
            or job.state in (JobState.CANCELED.value, JobState.COMPLETED.value)
        )


def _advance_job(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    progress: int,
) -> JobModel | None:
    with session_factory() as db:
        job: JobModel | None = db.get(JobModel, job_id)
        if job is None or job.institution_id != institution_id:
            return None
        if job.state in (JobState.CANCELED.value, JobState.COMPLETED.value):
            return job
        job.state = JobState.PROCESSING.value
        job.progress = progress
        db.commit()
        return job


def _persist_transcription(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    media_id: str,
    language: str,
    result: TranscriptionResult,
) -> tuple[str, JobModel | None]:
    with session_factory() as db:
        job = db.scalar(
            select(JobModel)
            .where(
                JobModel.id == job_id,
                JobModel.institution_id == institution_id,
            )
            .with_for_update()
        )
        if job is None:
            return "not_found", None
        if job.state == JobState.CANCELED.value:
            return "canceled", job
        if job.state == JobState.COMPLETED.value:
            return "completed", job

        transcript_id = str(uuid4())
        transcript = TranscriptModel(
            id=transcript_id,
            institution_id=institution_id,
            media_id=media_id,
            language=result.language or language,
        )
        db.add(transcript)
        db.flush()
        speaker_ids = {speaker.id: str(uuid4()) for speaker in result.speakers}
        for speaker in result.speakers:
            db.add(
                SpeakerModel(
                    id=speaker_ids[speaker.id],
                    institution_id=institution_id,
                    transcript_id=transcript_id,
                    name=speaker.name,
                )
            )
        for segment in result.segments:
            db.add(
                TranscriptSegmentModel(
                    id=str(uuid4()),
                    institution_id=institution_id,
                    transcript_id=transcript_id,
                    speaker_id=speaker_ids.get(segment.speaker_id) if segment.speaker_id else None,
                    start_ms=segment.start_ms,
                    end_ms=segment.end_ms,
                    text=segment.text,
                    confidence=segment.confidence,
                )
            )
        job.progress = 100
        job.state = JobState.COMPLETED.value
        job.error = None
        db.commit()
        return "completed", job


async def _transcribe_with_cancellation(
    provider: TranscriptionProvider,
    audio_path: str,
    *,
    language: str,
    expected_speakers: int | None,
    is_canceled: Callable[[], bool],
) -> TranscriptionResult | None:
    transcription = asyncio.create_task(
        provider.transcribe(
            audio_path,
            language=language,
            expected_speakers=expected_speakers,
        )
    )
    while True:
        done, _ = await asyncio.wait({transcription}, timeout=1)
        if done:
            return await transcription
        if await asyncio.to_thread(is_canceled):
            transcription.cancel()
            try:
                await transcription
            except asyncio.CancelledError:
                return None


def _update_progress(
    self: Task,
    session_factory: Any,
    job_id: str,
    institution_id: str,
    progress: int,
) -> str | None:
    job = _advance_job(session_factory, job_id, institution_id, progress)
    if job is None:
        return "not_found"
    if job.state == JobState.CANCELED.value:
        return "canceled"
    self.update_state(
        task_id=self.request.id,
        state="PROGRESS",
        meta={"job_id": job_id, "progress": progress},
    )
    return None


def _run_async(coroutine: Coroutine[Any, Any, Any]) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coroutine).result()


def _mark_failed(
    session_factory: Any,
    job_id: str,
    institution_id: str,
    error: Exception,
    attempts: int,
) -> JobModel | None:
    with session_factory() as db:
        job: JobModel | None = db.get(JobModel, job_id)
        if job is None or job.institution_id != institution_id:
            return None
        if job.state == JobState.CANCELED.value:
            return job
        job.state = JobState.FAILED.value
        job.attempts = max(job.attempts, attempts)
        job.error = str(error)[:2000]
        db.commit()
        return job


def run_job_impl(self: Task, job_id: str, institution_id: str) -> dict[str, Any]:
    app_config = self.app.conf
    settings = Settings(
        database_url=str(app_config.docflow_database_url),
        storage_endpoint=app_config.docflow_storage_endpoint,
        storage_access_key=app_config.docflow_storage_access_key,
        storage_secret_key=app_config.docflow_storage_secret_key,
        storage_region=str(app_config.docflow_storage_region),
        storage_bucket_media_raw=str(app_config.docflow_storage_bucket_media_raw),
        ffmpeg_binary=str(app_config.docflow_ffmpeg_binary),
        ffmpeg_timeout_seconds=float(app_config.docflow_ffmpeg_timeout_seconds),
        transcription_provider=str(app_config.docflow_transcription_provider),
        deepgram_api_key=str(app_config.docflow_deepgram_api_key),
        deepgram_api_url=str(app_config.docflow_deepgram_api_url),
        deepgram_model=str(app_config.docflow_deepgram_model),
        deepgram_timeout_seconds=float(app_config.docflow_deepgram_timeout_seconds),
    )
    session_factory = create_session_factory(settings)
    with session_factory() as db:
        job: JobModel | None = db.get(JobModel, job_id)
        if job is None or job.institution_id != institution_id:
            return {"job_id": job_id, "status": "not_found"}
        if job.state == JobState.CANCELED.value:
            return {"job_id": job_id, "status": "canceled"}
        if job.state == JobState.COMPLETED.value:
            return {"job_id": job_id, "status": "completed", "progress": 100}
        job.state = JobState.PROCESSING.value
        job.progress = 0
        job.error = None
        job.attempts = max(job.attempts, int(getattr(self.request, "retries", 0)) + 1)
        media_id = job.resource_id
        payload = dict(job.payload or {})
        job_type = job.type
        db.commit()

    retry_number = int(getattr(self.request, "retries", 0))
    try:
        if job_type != JobType.TRANSCRIPTION.value:
            raise TranscriptionInputError(f"Tipo de job não suportado: {job_type}")
        if (
            not settings.storage_endpoint
            or not settings.storage_access_key
            or not settings.storage_secret_key
        ):
            raise TranscriptionInputError("Storage S3 não configurado para transcrição")

        with session_factory() as db:
            media: MediaModel | None = db.get(MediaModel, media_id)
            if (
                media is None
                or media.institution_id != institution_id
                or media.status != "READY"
                or media.has_audio is not True
            ):
                raise TranscriptionInputError(
                    "A mídia não está disponível ou não contém áudio validado"
                )
            bucket, key = media.storage_bucket, media.storage_key

        if progress_result := _update_progress(self, session_factory, job_id, institution_id, 5):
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
                int(settings.ffmpeg_timeout_seconds) + 900,
            ),
        )
        normalizer = FFmpegAudioNormalizer(
            settings.ffmpeg_binary,
            settings.ffmpeg_timeout_seconds,
        )

        def is_canceled() -> bool:
            return _is_job_canceled(session_factory, job_id, institution_id)

        with normalizer.normalize(media_url, is_canceled=is_canceled) as audio_path:
            if is_canceled():
                return {"job_id": job_id, "status": "canceled"}
            if progress_result := _update_progress(
                self, session_factory, job_id, institution_id, 35
            ):
                return {"job_id": job_id, "status": progress_result}

            language_value = payload.get("language", "pt-BR")
            if not isinstance(language_value, str):
                raise TranscriptionInputError("O idioma da transcrição é inválido")
            language = language_value
            expected_speakers_value = payload.get("expected_speakers")
            if expected_speakers_value is not None and (
                isinstance(expected_speakers_value, bool)
                or not isinstance(expected_speakers_value, int)
                or expected_speakers_value < 1
            ):
                raise TranscriptionInputError("O número esperado de falantes deve ser positivo")
            expected_speakers = expected_speakers_value
            provider = create_transcription_provider(settings)
            if progress_result := _update_progress(
                self, session_factory, job_id, institution_id, 50
            ):
                return {"job_id": job_id, "status": progress_result}
            result = _run_async(
                _transcribe_with_cancellation(
                    provider,
                    str(audio_path),
                    language=language,
                    expected_speakers=expected_speakers,
                    is_canceled=is_canceled,
                )
            )
            if result is None or is_canceled():
                return {"job_id": job_id, "status": "canceled"}
            if progress_result := _update_progress(
                self, session_factory, job_id, institution_id, 90
            ):
                return {"job_id": job_id, "status": progress_result}

        status, completed_job = _persist_transcription(
            session_factory,
            job_id,
            institution_id,
            media_id,
            language,
            result,
        )
        if status != "completed":
            return {"job_id": job_id, "status": status}
        if completed_job is not None:
            self.update_state(
                task_id=self.request.id,
                state="PROGRESS",
                meta={"job_id": job_id, "progress": 100},
            )
            _notify_job_result(settings, session_factory, completed_job, is_success=True)
        return {"job_id": job_id, "status": "completed", "progress": 100}
    except AudioNormalizationCanceled:
        return {"job_id": job_id, "status": "canceled"}
    except Exception as exc:
        if _is_job_canceled(session_factory, job_id, institution_id):
            return {"job_id": job_id, "status": "canceled"}
        if isinstance(exc, TranscriptionInputError) or retry_number >= MAX_TRANSCRIPTION_RETRIES:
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
            job = db.get(JobModel, job_id)
            if job is None or job.institution_id != institution_id:
                return {"job_id": job_id, "status": "not_found"}
            if job.state == JobState.CANCELED.value:
                return {"job_id": job_id, "status": "canceled"}
            job.state = JobState.QUEUED.value
            job.attempts = max(job.attempts, retry_number + 1)
            job.error = str(exc)[:2000]
            db.commit()
        retry_after = (
            exc.retry_after_seconds if isinstance(exc, TranscriptionRateLimitError) else None
        )
        countdown = min(30 * (2**retry_number), 600)
        if retry_after is not None:
            countdown = min(max(0, int(retry_after)), 600)
        raise self.retry(exc=exc, countdown=countdown) from exc
