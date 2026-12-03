from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from fastapi.testclient import TestClient

from docflow.core.metrics import (
    PROMETHEUS_CONTENT_TYPE,
    MetricsRegistry,
    PrometheusMetricsMiddleware,
)


def _build_metrics_app() -> tuple[FastAPI, MetricsRegistry]:
    registry = MetricsRegistry()
    app = FastAPI()
    app.add_middleware(PrometheusMetricsMiddleware, registry=registry)

    @app.get("/items/{item_id}")
    async def read_item(item_id: str) -> dict[str, str]:
        return {"item_id": item_id}

    @app.get("/fail-400")
    async def fail_400() -> None:
        raise HTTPException(status_code=400, detail="bad")

    @app.get("/fail-500")
    async def fail_500() -> None:
        raise HTTPException(status_code=503, detail="unavailable")

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> PlainTextResponse:
        return PlainTextResponse(
            content=registry.render_prometheus(),
            media_type=PROMETHEUS_CONTENT_TYPE,
        )

    return app, registry


def test_metrics_registry_renders_all_four_golden_signals() -> None:
    registry = MetricsRegistry(buckets=(0.05, 0.5))
    registry.inc_in_progress()
    registry.observe_request(
        method="get",
        path="/api/v1/documents/{document_id}",
        status_code=200,
        duration_seconds=0.02,
    )
    registry.observe_request(
        method="POST",
        path="/api/v1/documents",
        status_code=500,
        duration_seconds=0.2,
    )
    registry.dec_in_progress()

    output = registry.render_prometheus()
    assert "# TYPE docflow_http_requests_total counter" in output
    assert (
        'docflow_http_requests_total{method="GET",path="/api/v1/documents/{document_id}",status="200"} 1'
        in output
    )
    assert "# TYPE docflow_http_errors_total counter" in output
    assert (
        'docflow_http_errors_total{method="POST",path="/api/v1/documents",status_class="5xx"} 1'
        in output
    )
    assert "# TYPE docflow_http_request_duration_seconds histogram" in output
    assert (
        'docflow_http_request_duration_seconds_bucket{method="GET",path="/api/v1/documents/{document_id}",le="0.05"} 1'
        in output
    )
    assert (
        'docflow_http_request_duration_seconds_count{method="POST",path="/api/v1/documents"} 1'
        in output
    )
    assert "# TYPE docflow_http_requests_in_progress gauge" in output
    assert "docflow_http_requests_in_progress 0" in output


def test_metrics_middleware_normalizes_routes_tracks_errors_and_excludes_metrics() -> None:
    app, _ = _build_metrics_app()
    client = TestClient(app)

    assert client.get("/items/123").status_code == 200
    assert client.get("/items/456").status_code == 200
    assert client.get("/fail-400").status_code == 400
    assert client.get("/fail-500").status_code == 503

    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain; version=0.0.4")
    body = response.text

    # Rota parametrizada normalizada para evitar explosão de cardinalidade
    assert 'docflow_http_requests_total{method="GET",path="/items/{item_id}",status="200"} 2' in body
    assert 'docflow_http_errors_total{method="GET",path="/fail-400",status_class="4xx"} 1' in body
    assert 'docflow_http_errors_total{method="GET",path="/fail-500",status_class="5xx"} 1' in body
    # /metrics não deve contabilizar a si mesmo
    assert 'path="/metrics"' not in body
    assert "docflow_http_requests_in_progress 0" in body
