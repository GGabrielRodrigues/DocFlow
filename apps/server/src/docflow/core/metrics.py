"""Instrumentação de observabilidade (INF-15 / Golden Signals) em formato Prometheus 0.0.4.

Expõe os quatro Golden Signals do Google SRE para a API FastAPI:
- Tráfego (`docflow_http_requests_total`)
- Erros (`docflow_http_errors_total`)
- Latência (`docflow_http_request_duration_seconds`)
- Saturação (`docflow_http_requests_in_progress`)
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

PROMETHEUS_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

DEFAULT_LATENCY_BUCKETS: tuple[float, ...] = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
)


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _format_labels(labels: dict[str, str]) -> str:
    parts = [f'{k}="{_escape_label(v)}"' for k, v in labels.items()]
    return "{" + ",".join(parts) + "}"


class MetricsRegistry:
    """Coletor thread-safe de métricas HTTP no formato de texto do Prometheus."""

    def __init__(self, buckets: tuple[float, ...] = DEFAULT_LATENCY_BUCKETS) -> None:
        self._buckets = tuple(sorted(buckets))
        self._lock = threading.Lock()
        self._requests_total: dict[tuple[str, str, str], int] = defaultdict(int)
        self._errors_total: dict[tuple[str, str, str], int] = defaultdict(int)
        self._duration_buckets: dict[tuple[str, str, float], int] = defaultdict(int)
        self._duration_inf: dict[tuple[str, str], int] = defaultdict(int)
        self._duration_sum: dict[tuple[str, str], float] = defaultdict(float)
        self._duration_count: dict[tuple[str, str], int] = defaultdict(int)
        self._in_progress: int = 0

    def inc_in_progress(self) -> None:
        with self._lock:
            self._in_progress += 1

    def dec_in_progress(self) -> None:
        with self._lock:
            self._in_progress = max(0, self._in_progress - 1)

    def observe_request(
        self,
        *,
        method: str,
        path: str,
        status_code: int,
        duration_seconds: float,
    ) -> None:
        norm_method = method.upper()
        norm_status = str(status_code)
        safe_duration = max(0.0, duration_seconds)

        with self._lock:
            self._requests_total[(norm_method, path, norm_status)] += 1
            if status_code >= 400:
                status_class = "5xx" if status_code >= 500 else "4xx"
                self._errors_total[(norm_method, path, status_class)] += 1

            for bound in self._buckets:
                if safe_duration <= bound:
                    self._duration_buckets[(norm_method, path, bound)] += 1
            self._duration_inf[(norm_method, path)] += 1
            self._duration_sum[(norm_method, path)] += safe_duration
            self._duration_count[(norm_method, path)] += 1

    def render_prometheus(self) -> str:
        with self._lock:
            requests_snapshot = dict(self._requests_total)
            errors_snapshot = dict(self._errors_total)
            buckets_snapshot = dict(self._duration_buckets)
            inf_snapshot = dict(self._duration_inf)
            sum_snapshot = dict(self._duration_sum)
            count_snapshot = dict(self._duration_count)
            in_progress = self._in_progress

        lines: list[str] = [
            "# HELP docflow_http_requests_total Total de requisições HTTP processadas (Golden Signal: Tráfego).",
            "# TYPE docflow_http_requests_total counter",
        ]
        for (method, path, status), count in sorted(requests_snapshot.items()):
            lbl = _format_labels({"method": method, "path": path, "status": status})
            lines.append(f"docflow_http_requests_total{lbl} {count}")

        lines.extend(
            [
                "# HELP docflow_http_errors_total Total de respostas HTTP de erro 4xx/5xx (Golden Signal: Erros).",
                "# TYPE docflow_http_errors_total counter",
            ]
        )
        for (method, path, status_class), count in sorted(errors_snapshot.items()):
            lbl = _format_labels(
                {"method": method, "path": path, "status_class": status_class}
            )
            lines.append(f"docflow_http_errors_total{lbl} {count}")

        lines.extend(
            [
                "# HELP docflow_http_request_duration_seconds Duração das requisições HTTP em segundos (Golden Signal: Latência).",
                "# TYPE docflow_http_request_duration_seconds histogram",
            ]
        )
        for method, path in sorted(count_snapshot.keys()):
            for bound in self._buckets:
                bucket_count = buckets_snapshot.get((method, path, bound), 0)
                lbl = _format_labels({"method": method, "path": path, "le": str(bound)})
                lines.append(f"docflow_http_request_duration_seconds_bucket{lbl} {bucket_count}")
            inf_lbl = _format_labels({"method": method, "path": path, "le": "+Inf"})
            lines.append(
                f"docflow_http_request_duration_seconds_bucket{inf_lbl} "
                f"{inf_snapshot.get((method, path), 0)}"
            )
            base_lbl = _format_labels({"method": method, "path": path})
            lines.append(
                f"docflow_http_request_duration_seconds_sum{base_lbl} "
                f"{sum_snapshot[(method, path)]:.6f}"
            )
            lines.append(
                f"docflow_http_request_duration_seconds_count{base_lbl} "
                f"{count_snapshot[(method, path)]}"
            )

        lines.extend(
            [
                "# HELP docflow_http_requests_in_progress Requisições HTTP em andamento (Golden Signal: Saturação).",
                "# TYPE docflow_http_requests_in_progress gauge",
                f"docflow_http_requests_in_progress {in_progress}",
            ]
        )
        return "\n".join(lines) + "\n"


def _resolve_route_path(scope: Scope) -> str:
    route: Any = scope.get("route")
    route_path = getattr(route, "path", None)
    if isinstance(route_path, str) and route_path:
        return route_path
    return str(scope.get("path", "/unknown"))


class PrometheusMetricsMiddleware:
    """Middleware ASGI que contabiliza os 4 Golden Signals para cada requisição HTTP."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        registry: MetricsRegistry,
        excluded_paths: frozenset[str] = frozenset({"/metrics"}),
    ) -> None:
        self.app = app
        self.registry = registry
        self.excluded_paths = excluded_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        raw_path = str(scope.get("path", ""))
        if raw_path in self.excluded_paths:
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "GET"))
        status_code = 500
        start = time.perf_counter()
        self.registry.inc_in_progress()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = time.perf_counter() - start
            self.registry.dec_in_progress()
            self.registry.observe_request(
                method=method,
                path=_resolve_route_path(scope),
                status_code=status_code,
                duration_seconds=duration,
            )
