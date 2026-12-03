from __future__ import annotations

import uvicorn
from celery import Celery
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from docflow.api.quotas import install_quota_support
from docflow.api.router import create_api_router
from docflow.application.usage import QuotaService
from docflow.core.celery import create_celery_app
from docflow.core.config import Settings, get_settings
from docflow.core.logging import configure_logging
from docflow.core.metrics import (
    PROMETHEUS_CONTENT_TYPE,
    MetricsRegistry,
    PrometheusMetricsMiddleware,
)
from docflow.core.middleware import (
    RequestBodyLimitMiddleware,
    RequestIdMiddleware,
    SecurityHeadersMiddleware,
)
from docflow.domain.ports.email import EmailSender
from docflow.domain.ports.llm import LLMProvider
from docflow.infra.database.models import (
    Base,
    ensure_sqlite_document_version_triggers,
    ensure_sqlite_template_version_triggers,
    seed_system_templates,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.email.smtp import SMTPEmailSender
from docflow.infra.llm import create_llm_provider
from docflow.infra.storage import InMemoryObjectStorage, ObjectStorage, S3ObjectStorage


def create_app(
    settings: Settings | None = None,
    storage: ObjectStorage | None = None,
    celery_app: Celery | None = None,
    llm_provider: LLMProvider | None = None,
    email_sender: EmailSender | None = None,
) -> FastAPI:
    app_settings = settings or get_settings()
    session_factory = create_session_factory(app_settings)
    if app_settings.database_url.startswith("sqlite"):
        engine = session_factory.kw["bind"]
        Base.metadata.create_all(engine)
        seed_system_templates(session_factory)
        ensure_sqlite_template_version_triggers(engine)
        ensure_sqlite_document_version_triggers(engine)
    configure_logging(app_settings.log_level)
    app = FastAPI(
        title="DocFlow API",
        version=app_settings.app_version,
        description="API HTTP.",
        docs_url="/docs" if app_settings.debug else None,
        redoc_url="/redoc" if app_settings.debug else None,
    )
    app.dependency_overrides[get_settings] = lambda: app_settings
    app.add_middleware(
        RequestBodyLimitMiddleware,
        max_body_bytes=app_settings.max_request_body_bytes,
    )
    install_quota_support(
        app,
        QuotaService(
            app_settings,
            session_factory,
            email_sender or SMTPEmailSender(app_settings),
        ),
    )
    app.add_middleware(RequestIdMiddleware)
    # CORS envolve o request ID e o limite de corpo para expor também respostas de erro.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_allowed_origins,
        allow_credentials=False,  # tokens vão no cabeçalho Authorization, não em cookies
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Request-ID",
            "Last-Event-ID",
        ],
        expose_headers=["X-Request-ID", "Retry-After", "Content-Disposition"],
        max_age=600,
    )
    app.add_middleware(SecurityHeadersMiddleware)
    metrics_registry = MetricsRegistry()
    app.state.metrics_registry = metrics_registry
    app.add_middleware(PrometheusMetricsMiddleware, registry=metrics_registry)

    @app.get("/metrics", include_in_schema=False)
    async def prometheus_metrics() -> PlainTextResponse:
        return PlainTextResponse(
            content=metrics_registry.render_prometheus(),
            media_type=PROMETHEUS_CONTENT_TYPE,
        )
    configured_storage = storage
    if configured_storage is None and app_settings.storage_endpoint:
        if not app_settings.storage_access_key or not app_settings.storage_secret_key:
            raise ValueError("Credenciais do storage são obrigatórias")
        configured_storage = S3ObjectStorage(
            endpoint=app_settings.storage_endpoint,
            access_key=app_settings.storage_access_key,
            secret_key=app_settings.storage_secret_key,
            region=app_settings.storage_region,
            public_endpoint=app_settings.storage_public_endpoint,
        )
    app.include_router(
        create_api_router(
            session_factory,
            configured_storage or InMemoryObjectStorage(),
            app_settings.storage_bucket_media_raw,
            celery_app or create_celery_app(app_settings),
            llm_provider=llm_provider or create_llm_provider(app_settings),
            documents_bucket=app_settings.storage_bucket_documents,
        )
    )
    return app


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "docflow.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
