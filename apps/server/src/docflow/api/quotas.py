"""Integração das cotas (BE-20) com a API: dependência e erro RFC 9457."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from docflow.application.usage import QuotaService, quota_problem_extension
from docflow.domain.usage import QuotaAlert, QuotaExceededError

QUOTA_EXCEEDED_TYPE = "https://api.docflow.com.br/errors/quota-exceeded"


def get_quota_service(request: Request) -> QuotaService:
    service: QuotaService = request.app.state.quota_service
    return service


async def notify_quota_alerts(service: QuotaService, alerts: list[QuotaAlert]) -> None:
    """Entrega avisos de cota fora do event loop (o envio SMTP é síncrono)."""
    if alerts:
        await run_in_threadpool(service.notify, alerts)


async def record_llm_usage(
    service: QuotaService,
    institution_id: str,
    *,
    input_tokens: int,
    output_tokens: int,
    source_type: str,
    source_id: str | None = None,
) -> None:
    """Contabiliza os tokens de uma chamada síncrona ao LLM e entrega avisos de cota."""
    alerts = await run_in_threadpool(
        lambda: service.record_llm_tokens_now(
            institution_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            source_type=source_type,
            source_id=source_id,
        )
    )
    await notify_quota_alerts(service, alerts)


async def quota_exceeded_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, QuotaExceededError)
    service = get_quota_service(request)
    await notify_quota_alerts(service, [service.exceeded_alert(exc)])
    return JSONResponse(
        status_code=422,
        media_type="application/problem+json",
        content={
            "type": QUOTA_EXCEEDED_TYPE,
            "title": "Cota de uso esgotada",
            "status": 422,
            "detail": exc.detail,
            "instance": request.url.path,
            "request_id": getattr(request.state, "request_id", None),
            "quota": quota_problem_extension(exc),
        },
    )


def install_quota_support(app: FastAPI, service: QuotaService) -> None:
    app.state.quota_service = service
    app.add_exception_handler(QuotaExceededError, quota_exceeded_handler)
