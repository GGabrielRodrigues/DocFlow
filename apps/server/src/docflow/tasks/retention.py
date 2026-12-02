"""Tarefa Celery da rotina de retenção (BE-21, RN-14).

Registrada como ``docflow.tasks.io.purge_expired_media`` (fila ``io``). O agendamento no
Celery Beat é responsabilidade da WK-11; a tarefa também pode ser chamada manualmente,
opcionalmente restrita a uma instituição.
"""

from __future__ import annotations

from typing import Any

from celery import Task

from docflow.application.retention import MediaRetentionService
from docflow.application.usage import QuotaService
from docflow.core.config import Settings
from docflow.infra.database.session import create_session_factory
from docflow.infra.storage import S3ObjectStorage


def purge_expired_media_impl(self: Task, institution_id: str | None = None) -> dict[str, Any]:
    app_config = self.app.conf
    settings = Settings(
        database_url=str(app_config.docflow_database_url),
        storage_endpoint=app_config.docflow_storage_endpoint,
        storage_access_key=app_config.docflow_storage_access_key,
        storage_secret_key=app_config.docflow_storage_secret_key,
        storage_region=str(app_config.docflow_storage_region),
        storage_bucket_media_processed=str(app_config.docflow_storage_bucket_media_processed),
    )
    if (
        not settings.storage_endpoint
        or not settings.storage_access_key
        or not settings.storage_secret_key
    ):
        # Sem storage não há como apagar os objetos: nada é excluído do banco.
        raise RuntimeError("Storage S3 não configurado para a rotina de retenção")

    storage = S3ObjectStorage(
        endpoint=settings.storage_endpoint,
        access_key=settings.storage_access_key,
        secret_key=settings.storage_secret_key,
        region=settings.storage_region,
    )
    session_factory = create_session_factory(settings)
    service = MediaRetentionService(
        session_factory,
        storage,
        QuotaService(settings, session_factory),
        extra_buckets=(settings.storage_bucket_media_processed,),
    )
    report = service.purge_expired_media(institution_id)
    return {"status": "completed", **report.as_dict()}
