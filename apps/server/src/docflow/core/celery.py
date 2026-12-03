from __future__ import annotations

from typing import Any

from celery import Celery, Task
from celery.schedules import crontab
from kombu.entity import Exchange, Queue

from docflow.core.config import Settings, get_settings


class DocFlowTask(Task):  # type: ignore[misc]
    """Base Task para o DocFlow com resiliência por padrão.

    Configura acks_late, reject_on_worker_lost e retentativas automáticas
    com backoff exponencial.
    """

    acks_late: bool = True
    reject_on_worker_lost: bool = True
    autoretry_for: tuple[type[Exception], ...] = (Exception,)
    retry_backoff: bool = True
    retry_backoff_max: int = 600
    retry_jitter: bool = True
    max_retries: int = 3


# Nomes das tarefas periódicas agendadas no Celery Beat (WK-11).
PURGE_EXPIRED_MEDIA_TASK = "docflow.tasks.io.purge_expired_media"
CLEANUP_ABANDONED_UPLOADS_TASK = "docflow.tasks.io.cleanup_abandoned_uploads"
CLEANUP_TEMP_FILES_TASK = "docflow.tasks.io.cleanup_temp_files"
CONSOLIDATE_USAGE_TASK = "docflow.tasks.io.consolidate_usage"

CELERY_BEAT_SCHEDULE: dict[str, dict[str, Any]] = {
    "consolidate-usage-daily": {
        "task": CONSOLIDATE_USAGE_TASK,
        "schedule": crontab(hour=2, minute=0),
        "options": {"queue": "io"},
    },
    "purge-expired-media-daily": {
        "task": PURGE_EXPIRED_MEDIA_TASK,
        "schedule": crontab(hour=3, minute=0),
        "options": {"queue": "io"},
    },
    "cleanup-temp-files-daily": {
        "task": CLEANUP_TEMP_FILES_TASK,
        "schedule": crontab(hour=4, minute=0),
        "options": {"queue": "io"},
    },
    "cleanup-abandoned-uploads-hourly": {
        "task": CLEANUP_ABANDONED_UPLOADS_TASK,
        "schedule": crontab(minute=15),
        "options": {"queue": "io"},
    },
}

DEFAULT_EXCHANGE = Exchange("docflow", type="direct")

CELERY_QUEUES: tuple[Queue, ...] = (
    Queue("io", DEFAULT_EXCHANGE, routing_key="io"),
    Queue("cpu", DEFAULT_EXCHANGE, routing_key="cpu"),
    Queue("ai", DEFAULT_EXCHANGE, routing_key="ai"),
)

CELERY_TASK_ROUTES: dict[str, dict[str, str]] = {
    "docflow.worker.ping_worker": {"queue": "io"},
    "docflow.tasks.io.*": {"queue": "io"},
    "docflow.tasks.cpu.*": {"queue": "cpu"},
    "docflow.tasks.ai.*": {"queue": "ai"},
    "docflow.tasks.jobs.*": {"queue": "ai"},
}

JOB_RUN_TASK = "docflow.tasks.jobs.run"
VIDEO_COMPRESSION_TASK = "docflow.tasks.cpu.compress_video"
DOCUMENT_EXPORT_TASK = "docflow.tasks.cpu.export_document"
# Margem do Celery sobre o tempo limite do FFmpeg (envio ao storage e ffprobe da saída).
COMPRESSION_TIME_LIMIT_MARGIN_SECONDS = 1800
# Margem do Celery sobre o tempo limite do LibreOffice (conversão + envio ao storage).
DOCUMENT_EXPORT_TIME_LIMIT_MARGIN_SECONDS = 60


def job_task_name(job_type: str) -> str:
    """Task que executa um job: compressão e exportação vão para a fila `cpu`; o resto, para `ai`."""
    if job_type == "VIDEO_COMPRESSION":
        return VIDEO_COMPRESSION_TASK
    if job_type == "DOCUMENT_EXPORT":
        return DOCUMENT_EXPORT_TASK
    return JOB_RUN_TASK


def _ping_worker_impl(self: Task, message: str = "pong") -> dict[str, Any]:
    delivery_info = getattr(self.request, "delivery_info", None) or {}
    routing_key = delivery_info.get("routing_key") or "io"
    return {
        "status": "ok",
        "message": message,
        "task_id": self.request.id,
        "queue": routing_key,
    }


def create_celery_app(settings: Settings | None = None) -> Celery:
    """Cria e configura uma instância do Celery App para o DocFlow."""
    cfg = settings or get_settings()
    app = Celery("docflow")

    broker = cfg.celery_broker_url or cfg.redis_url
    backend = cfg.celery_result_backend or cfg.redis_url

    app.conf.update(
        broker_url=broker,
        result_backend=backend,
        docflow_database_url=cfg.database_url,
        docflow_storage_endpoint=cfg.storage_endpoint,
        docflow_storage_access_key=cfg.storage_access_key,
        docflow_storage_secret_key=cfg.storage_secret_key,
        docflow_storage_region=cfg.storage_region,
        docflow_storage_bucket_media_raw=cfg.storage_bucket_media_raw,
        docflow_storage_bucket_media_processed=cfg.storage_bucket_media_processed,
        docflow_storage_bucket_documents=cfg.storage_bucket_documents,
        docflow_ffprobe_binary=cfg.ffprobe_binary,
        docflow_ffprobe_timeout_seconds=cfg.ffprobe_timeout_seconds,
        docflow_ffmpeg_binary=cfg.ffmpeg_binary,
        docflow_ffmpeg_timeout_seconds=cfg.ffmpeg_timeout_seconds,
        docflow_compression_timeout_seconds=cfg.compression_timeout_seconds,
        docflow_compression_threads=cfg.compression_threads,
        docflow_libreoffice_binary=cfg.libreoffice_binary,
        docflow_libreoffice_timeout_seconds=cfg.libreoffice_timeout_seconds,
        docflow_transcription_provider=cfg.transcription_provider,
        docflow_deepgram_api_key=cfg.deepgram_api_key,
        docflow_deepgram_api_url=cfg.deepgram_api_url,
        docflow_deepgram_model=cfg.deepgram_model,
        docflow_deepgram_timeout_seconds=cfg.deepgram_timeout_seconds,
        docflow_llm_provider=cfg.llm_provider,
        docflow_gemini_api_key=cfg.gemini_api_key,
        docflow_gemini_model=cfg.gemini_model,
        docflow_llm_timeout_seconds=cfg.llm_timeout_seconds,
        docflow_llm_max_retries=cfg.llm_max_retries,
        docflow_llm_max_output_tokens=cfg.llm_max_output_tokens,
        task_always_eager=cfg.celery_task_always_eager,
        task_eager_propagates=True,
        task_queues=CELERY_QUEUES,
        task_default_queue=cfg.celery_task_default_queue,
        task_default_exchange="docflow",
        task_default_routing_key=cfg.celery_task_default_queue,
        task_routes=CELERY_TASK_ROUTES,
        beat_schedule=CELERY_BEAT_SCHEDULE,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        worker_prefetch_multiplier=1,
        broker_transport_options={"visibility_timeout": 14400},
        result_backend_transport_options={"visibility_timeout": 14400},
        result_expires=86400,
        task_annotations={
            "*": {
                "retry_backoff": True,
                "retry_backoff_max": 600,
                "retry_jitter": True,
                "max_retries": 3,
                "acks_late": True,
                "reject_on_worker_lost": True,
            }
        },
    )

    register_tasks(app)
    return app


def register_tasks(app: Celery) -> None:
    """Registra as tarefas padrão do sistema no Celery App."""
    from docflow.tasks.compression import compress_video_impl
    from docflow.tasks.document_export import export_document_impl
    from docflow.tasks.jobs import run_job_impl
    from docflow.tasks.media import validate_media_impl
    from docflow.tasks.retention import purge_expired_media_impl
    from docflow.tasks.scheduled import (
        cleanup_abandoned_uploads_impl,
        cleanup_temp_files_impl,
        consolidate_usage_impl,
    )

    app.task(
        _ping_worker_impl,
        name="docflow.worker.ping_worker",
        base=DocFlowTask,
        bind=True,
    )
    app.task(
        run_job_impl,
        name="docflow.tasks.jobs.run",
        base=DocFlowTask,
        bind=True,
    )
    compression_soft_limit = (
        float(app.conf.get("docflow_compression_timeout_seconds", 14_400))
        + COMPRESSION_TIME_LIMIT_MARGIN_SECONDS
    )
    app.task(
        compress_video_impl,
        name=VIDEO_COMPRESSION_TASK,
        base=DocFlowTask,
        bind=True,
        soft_time_limit=compression_soft_limit,
        time_limit=compression_soft_limit + 60,
    )
    export_soft_limit = (
        float(app.conf.get("docflow_libreoffice_timeout_seconds", 300))
        + DOCUMENT_EXPORT_TIME_LIMIT_MARGIN_SECONDS
    )
    app.task(
        export_document_impl,
        name=DOCUMENT_EXPORT_TASK,
        base=DocFlowTask,
        bind=True,
        shared=False,
        soft_time_limit=export_soft_limit,
        time_limit=export_soft_limit + 60,
    )
    app.task(
        validate_media_impl,
        name="docflow.tasks.io.validate_media",
        base=DocFlowTask,
        bind=True,
    )
    # Rotina de retenção (BE-21, RN-14) e demais tarefas agendadas no Celery Beat (WK-11).
    app.task(
        purge_expired_media_impl,
        name=PURGE_EXPIRED_MEDIA_TASK,
        base=DocFlowTask,
        bind=True,
    )
    app.task(
        cleanup_abandoned_uploads_impl,
        name=CLEANUP_ABANDONED_UPLOADS_TASK,
        base=DocFlowTask,
        bind=True,
    )
    app.task(
        cleanup_temp_files_impl,
        name=CLEANUP_TEMP_FILES_TASK,
        base=DocFlowTask,
        bind=True,
    )
    app.task(
        consolidate_usage_impl,
        name=CONSOLIDATE_USAGE_TASK,
        base=DocFlowTask,
        bind=True,
    )


celery_app: Celery = create_celery_app()
ping_worker: Task = celery_app.tasks["docflow.worker.ping_worker"]

__all__ = [
    "CELERY_BEAT_SCHEDULE",
    "CELERY_QUEUES",
    "CELERY_TASK_ROUTES",
    "CLEANUP_ABANDONED_UPLOADS_TASK",
    "CLEANUP_TEMP_FILES_TASK",
    "CONSOLIDATE_USAGE_TASK",
    "DEFAULT_EXCHANGE",
    "PURGE_EXPIRED_MEDIA_TASK",
    "DocFlowTask",
    "DOCUMENT_EXPORT_TASK",
    "JOB_RUN_TASK",
    "VIDEO_COMPRESSION_TASK",
    "celery_app",
    "create_celery_app",
    "job_task_name",
    "ping_worker",
    "register_tasks",
]
