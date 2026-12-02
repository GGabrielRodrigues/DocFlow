from celery import Celery
from fastapi import APIRouter
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.audit import router as audit_router
from docflow.api.routers.auth import router as auth_router
from docflow.api.routers.compression import create_compression_requests_router
from docflow.api.routers.dashboard import create_dashboard_router
from docflow.api.routers.documents import create_documents_router
from docflow.api.routers.health import router as health_router
from docflow.api.routers.institutions import (
    create_institution_profile_router,
    create_institutions_router,
)
from docflow.api.routers.jobs import create_jobs_router
from docflow.api.routers.lgpd import create_lgpd_router
from docflow.api.routers.media import create_media_router
from docflow.api.routers.search import create_search_router
from docflow.api.routers.templates import create_templates_router
from docflow.api.routers.transcripts import (
    create_transcription_requests_router,
    create_transcripts_router,
)
from docflow.api.routers.users import router as users_router
from docflow.application.media import CeleryMetadataValidationWorker, MediaUploadService
from docflow.domain.ports.llm import LLMProvider
from docflow.infra.database.upload_sessions import SqlAlchemyUploadSessionRepository
from docflow.infra.storage import ObjectStorage, S3ObjectStorage


def create_api_router(
    session_factory: sessionmaker[Session],
    storage: ObjectStorage,
    media_bucket: str = "media-raw",
    celery_app: Celery | None = None,
    *,
    llm_provider: LLMProvider,
    documents_bucket: str = "documents",
) -> APIRouter:
    router = APIRouter()
    router.include_router(health_router)
    router.include_router(create_institutions_router(session_factory))
    router.include_router(create_institution_profile_router(session_factory))
    router.include_router(create_lgpd_router(session_factory))
    metadata_worker = None
    if isinstance(storage, S3ObjectStorage) and celery_app is not None:
        metadata_worker = CeleryMetadataValidationWorker(
            celery_app.tasks["docflow.tasks.io.validate_media"]
        )
    router.include_router(
        create_media_router(
            session_factory,
            MediaUploadService(
                storage,
                media_bucket,
                metadata_worker,
                SqlAlchemyUploadSessionRepository(session_factory),
            ),
        )
    )
    if celery_app is not None:
        router.include_router(create_jobs_router(session_factory, celery_app))

    v1_router = APIRouter(prefix="/api/v1")
    v1_router.include_router(audit_router)
    v1_router.include_router(auth_router)
    v1_router.include_router(create_transcripts_router(session_factory))
    if celery_app is not None:
        v1_router.include_router(
            create_transcription_requests_router(session_factory, celery_app)
        )
        v1_router.include_router(create_compression_requests_router(session_factory, celery_app))
    v1_router.include_router(create_templates_router(session_factory))
    v1_router.include_router(
        create_documents_router(
            session_factory,
            llm_provider,
            celery_app,
            storage=storage,
            documents_bucket=documents_bucket,
        )
    )
    v1_router.include_router(users_router)
    v1_router.include_router(create_search_router(session_factory))
    v1_router.include_router(create_dashboard_router(session_factory))
    router.include_router(v1_router)
    return router
