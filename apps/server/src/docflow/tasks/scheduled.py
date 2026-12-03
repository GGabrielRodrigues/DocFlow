"""Tarefas periódicas agendadas no Celery Beat (WK-11).

Cobre:
- Limpeza de sessões de upload multipart abandonadas/expiradas (`BE-28`);
- Limpeza de diretórios/arquivos temporários órfãos do DocFlow;
- Consolidação/reconciliação de uso de armazenamento por instituição (`BE-20`).

A tarefa de retenção/expiração (`docflow.tasks.io.purge_expired_media`, `BE-21`) é
implementada em `docflow.tasks.retention` e agendada junto com estas em `CELERY_BEAT_SCHEDULE`.
"""

from __future__ import annotations

import logging
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from celery import Task
from sqlalchemy import func, select

from docflow.application.media import MediaUploadService
from docflow.application.usage import QuotaService
from docflow.core.config import Settings
from docflow.domain.usage import UsageMetric
from docflow.infra.database.models import InstitutionModel, MediaModel, UsageRecordModel
from docflow.infra.database.session import create_session_factory
from docflow.infra.database.upload_sessions import SqlAlchemyUploadSessionRepository
from docflow.infra.storage import InMemoryObjectStorage, ObjectStorage, S3ObjectStorage

logger = logging.getLogger("docflow.scheduled")

DOCFLOW_TEMP_PREFIXES: tuple[str, ...] = (
    "docflow-export-",
    "docflow-compress-",
    "docflow-audio-",
    "docflow-transcribe-",
)


def _settings_from_task(task: Task) -> Settings:
    app_config = task.app.conf
    return Settings(
        database_url=str(app_config.docflow_database_url),
        storage_endpoint=app_config.docflow_storage_endpoint,
        storage_access_key=app_config.docflow_storage_access_key,
        storage_secret_key=app_config.docflow_storage_secret_key,
        storage_region=str(app_config.docflow_storage_region),
        storage_bucket_media_raw=str(app_config.docflow_storage_bucket_media_raw),
        storage_bucket_media_processed=str(app_config.docflow_storage_bucket_media_processed),
        storage_bucket_documents=str(app_config.docflow_storage_bucket_documents),
    )


def _path_size_bytes(path: Path) -> int:
    if path.is_file() or path.is_symlink():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    total = 0
    for child in path.rglob("*"):
        if child.is_file():
            try:
                total += child.stat().st_size
            except OSError:
                continue
    return total


def cleanup_temp_files(
    base_dir: Path | None = None,
    *,
    max_age_hours: int = 24,
    now_timestamp: float | None = None,
) -> dict[str, int]:
    """Remove diretórios e arquivos temporários órfãos com prefixo `docflow-*`."""
    if max_age_hours < 0:
        raise ValueError("max_age_hours não pode ser negativo")

    root = base_dir if base_dir is not None else Path(tempfile.gettempdir())
    if not root.is_dir():
        return {"removed_entries": 0, "reclaimed_bytes": 0, "errors": 0}

    cutoff = (now_timestamp if now_timestamp is not None else time.time()) - (
        max_age_hours * 3600
    )
    removed_entries = 0
    reclaimed_bytes = 0
    errors = 0

    for entry in root.iterdir():
        if not entry.name.startswith(DOCFLOW_TEMP_PREFIXES):
            continue
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            continue
        if mtime > cutoff:
            continue

        entry_bytes = _path_size_bytes(entry)
        try:
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink(missing_ok=True)
            removed_entries += 1
            reclaimed_bytes += entry_bytes
        except OSError:
            errors += 1
            logger.warning("Falha ao remover temporário órfão %s", entry)

    return {
        "removed_entries": removed_entries,
        "reclaimed_bytes": reclaimed_bytes,
        "errors": errors,
    }


def cleanup_temp_files_impl(self: Task, max_age_hours: int = 24) -> dict[str, Any]:
    """Task periódica para limpeza de arquivos temporários de exportação/FFmpeg."""
    report = cleanup_temp_files(max_age_hours=max_age_hours)
    return {"status": "completed", **report}


def cleanup_abandoned_uploads_impl(self: Task) -> dict[str, Any]:
    """Task periódica que aborta uploads multipart expirados e limpa sessões órfãs (BE-28)."""
    settings = _settings_from_task(self)
    session_factory = create_session_factory(settings)
    storage: ObjectStorage
    if settings.storage_endpoint and settings.storage_access_key and settings.storage_secret_key:
        storage = S3ObjectStorage(
            endpoint=settings.storage_endpoint,
            access_key=settings.storage_access_key,
            secret_key=settings.storage_secret_key,
            region=settings.storage_region,
        )
    else:
        storage = InMemoryObjectStorage()

    upload_service = MediaUploadService(
        storage=storage,
        bucket=settings.storage_bucket_media_raw,
        sessions=SqlAlchemyUploadSessionRepository(session_factory),
    )
    removed_ids = upload_service.cleanup_expired_sessions()

    marked_failed = 0
    if removed_ids:
        id_strings = [str(media_id) for media_id in removed_ids]
        with session_factory() as db:
            stuck_media = list(
                db.scalars(
                    select(MediaModel).where(
                        MediaModel.id.in_(id_strings),
                        MediaModel.status == "UPLOADING",
                    )
                ).all()
            )
            for media in stuck_media:
                media.status = "FAILED"
                media.validation_error = "Upload expirado e limpo automaticamente"
                marked_failed += 1
            if marked_failed:
                db.commit()

    return {
        "status": "completed",
        "expired_sessions_cleaned": len(removed_ids),
        "media_marked_failed": marked_failed,
    }


def consolidate_usage_impl(self: Task) -> dict[str, Any]:
    """Task periódica que reconcilia o uso de armazenamento por instituição (BE-20)."""
    settings = _settings_from_task(self)
    session_factory = create_session_factory(settings)
    quota_service = QuotaService(settings, session_factory)

    institutions_checked = 0
    adjustments_created = 0
    total_drift_bytes = 0
    alerts_sent = 0
    now = datetime.now(UTC)

    with session_factory() as db:
        institution_ids = list(db.scalars(select(InstitutionModel.id)).all())

    for institution_id in institution_ids:
        institutions_checked += 1
        with session_factory() as db:
            actual_bytes = int(
                db.scalar(
                    select(func.coalesce(func.sum(MediaModel.size_bytes), 0)).where(
                        MediaModel.institution_id == institution_id,
                        MediaModel.status.notin_(("DELETED", "FAILED")),
                    )
                )
                or 0
            )
            recorded_bytes = quota_service.used(db, institution_id, UsageMetric.STORAGE_BYTES)
            drift = actual_bytes - recorded_bytes
            if drift != 0:
                db.add(
                    UsageRecordModel(
                        id=str(uuid4()),
                        institution_id=institution_id,
                        metric=UsageMetric.STORAGE_BYTES.value,
                        quantity=drift,
                        source_type="usage_consolidation",
                        source_id=f"reconcile-{now.strftime('%Y%m%d')}",
                        idempotency_key=f"consolidate-storage:{now.strftime('%Y%m%d')}:{drift}",
                    )
                )
                db.commit()
                adjustments_created += 1
                total_drift_bytes += abs(drift)

    return {
        "status": "completed",
        "institutions_checked": institutions_checked,
        "adjustments_created": adjustments_created,
        "total_drift_bytes": total_drift_bytes,
        "alerts_sent": alerts_sent,
    }
