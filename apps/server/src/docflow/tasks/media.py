from __future__ import annotations

import logging
from typing import Any

from celery import Task

from docflow.core.config import Settings
from docflow.domain.media import MediaValidationError, validate_media_metadata
from docflow.infra.database.models import MediaModel
from docflow.infra.database.session import create_session_factory
from docflow.infra.media_probe import FFprobeMetadataExtractor
from docflow.infra.storage import S3ObjectStorage, StorageError

logger = logging.getLogger("docflow.media")


def validate_media_impl(self: Task, media_id: str) -> dict[str, Any]:
    app_config = self.app.conf
    settings = Settings(
        database_url=str(app_config.docflow_database_url),
        storage_endpoint=app_config.docflow_storage_endpoint,
        storage_access_key=app_config.docflow_storage_access_key,
        storage_secret_key=app_config.docflow_storage_secret_key,
        storage_region=str(app_config.docflow_storage_region),
        ffprobe_binary=str(app_config.docflow_ffprobe_binary),
        ffprobe_timeout_seconds=float(app_config.docflow_ffprobe_timeout_seconds),
    )
    if not settings.storage_endpoint or not settings.storage_access_key or not settings.storage_secret_key:
        raise RuntimeError("Storage S3 não configurado para validar a mídia")

    session_factory = create_session_factory(settings)
    storage = S3ObjectStorage(
        endpoint=settings.storage_endpoint,
        access_key=settings.storage_access_key,
        secret_key=settings.storage_secret_key,
        region=settings.storage_region,
    )
    with session_factory() as db:
        media = db.get(MediaModel, media_id)
        if media is None:
            return {"media_id": media_id, "status": "NOT_FOUND"}
        if media.status != "PROCESSING":
            return {"media_id": media_id, "status": media.status}
        bucket, key = media.storage_bucket, media.storage_key

    try:
        media_url = storage.presign_object(bucket=bucket, key=key)
        metadata = FFprobeMetadataExtractor(
            settings.ffprobe_binary,
            settings.ffprobe_timeout_seconds,
        ).extract(media_url)
        validate_media_metadata(metadata)
    except MediaValidationError as error:
        try:
            storage.delete_object(bucket=bucket, key=key)
        except StorageError:
            logger.exception("Falha ao remover mídia rejeitada %s", media_id)
        with session_factory() as db:
            media = db.get(MediaModel, media_id)
            if media is not None and media.status == "PROCESSING":
                media.status = "FAILED"
                media.validation_error = str(error)
                db.commit()
        return {"media_id": media_id, "status": "FAILED", "error": str(error)}
    except Exception as error:
        retry_number = int(getattr(self.request, "retries", 0))
        if retry_number >= self.max_retries:
            with session_factory() as db:
                media = db.get(MediaModel, media_id)
                if media is not None and media.status == "PROCESSING":
                    media.status = "FAILED"
                    media.validation_error = (
                        "Não foi possível validar a mídia. Tente enviá-la novamente."
                    )
                    db.commit()
            logger.exception("Falha definitiva ao validar mídia %s", media_id)
        raise error

    with session_factory() as db:
        media = db.get(MediaModel, media_id)
        if media is None:
            return {"media_id": media_id, "status": "NOT_FOUND"}
        if media.status != "PROCESSING":
            return {"media_id": media_id, "status": media.status}
        media.duration_seconds = metadata.duration_seconds
        media.audio_codec = metadata.audio_codec
        media.video_codec = metadata.video_codec
        media.width = metadata.width
        media.height = metadata.height
        media.has_audio = metadata.has_audio
        media.validation_error = None
        media.status = "READY"
        db.commit()
    return {"media_id": media_id, "status": "READY"}
