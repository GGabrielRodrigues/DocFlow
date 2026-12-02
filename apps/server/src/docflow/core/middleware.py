import json
import logging
from time import perf_counter
from uuid import uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from docflow.core.logging import request_id_context

MAX_REQUEST_ID_LENGTH = 128
SECURITY_HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"permissions-policy", b"camera=(), geolocation=()"),
    (b"x-permitted-cross-domain-policies", b"none"),
)
logger = logging.getLogger("docflow.http")


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        request_id = self._request_id(headers.get(b"x-request-id"))
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_context.set(request_id)
        started_at = perf_counter()
        status_code = 500
        response_started = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                response_headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != b"x-request-id"
                ]
                response_headers.append((b"x-request-id", request_id.encode()))
                message = {**message, "headers": response_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            # Responde aqui (dentro do CORS) em vez de deixar a exceção chegar ao
            # ServerErrorMiddleware do Starlette, que fica fora do CORS: assim o navegador
            # consegue ler o 500 e o request_id para suporte.
            logger.exception(
                "Unhandled error while processing request",
                extra={"event": "http_unhandled_error", "request_id": request_id},
            )
            if response_started:
                raise
            status_code = 500
            await self._send_internal_error(send_with_request_id, request_id)
        finally:
            logger.info(
                "HTTP request completed",
                extra={
                    "event": "http_request_completed",
                    "request_id": request_id,
                    "method": scope.get("method"),
                    "path": scope.get("path"),
                    "status_code": status_code,
                    "duration_ms": round((perf_counter() - started_at) * 1000, 2),
                },
            )
            request_id_context.reset(token)

    @staticmethod
    async def _send_internal_error(send: Send, request_id: str) -> None:
        body = json.dumps(
            {
                "type": "https://api.docflow.com.br/errors/internal-error",
                "title": "Erro interno do servidor",
                "status": 500,
                "detail": "Ocorreu um erro inesperado. Informe o request_id ao suporte.",
                "request_id": request_id,
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 500,
                "headers": [
                    (b"content-type", b"application/problem+json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    @staticmethod
    def _request_id(value: bytes | None) -> str:
        if value is None:
            return uuid4().hex

        try:
            request_id = value.decode("ascii")
        except UnicodeDecodeError:
            return uuid4().hex

        if 0 < len(request_id) <= MAX_REQUEST_ID_LENGTH and request_id.isprintable():
            return request_id
        return uuid4().hex


class _RequestBodyTooLarge(Exception):
    pass


class RequestBodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        self.app = app
        if max_body_bytes < 1:
            raise ValueError("O limite do corpo da requisição deve ser positivo")
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        content_lengths = [
            value for name, value in scope.get("headers", []) if name.lower() == b"content-length"
        ]
        if content_lengths:
            if len(content_lengths) != 1 or not content_lengths[0].isdigit():
                await self._send_problem(scope, send, 400, "Content-Length inválido")
                return
            if int(content_lengths[0]) > self.max_body_bytes:
                await self._send_problem(scope, send, 413, "Corpo da requisição excede o limite")
                return

        received_bytes = 0
        response_started = False

        async def receive_with_limit() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_body_bytes:
                    raise _RequestBodyTooLarge
            return message

        async def track_response_start(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive_with_limit, track_response_start)
        except _RequestBodyTooLarge:
            if response_started:
                raise
            await self._send_problem(
                scope,
                track_response_start,
                413,
                "Corpo da requisição excede o limite",
            )

    @staticmethod
    async def _send_problem(
        scope: Scope,
        send: Send,
        status_code: int,
        detail: str,
    ) -> None:
        request_id = scope.get("state", {}).get("request_id")
        body = json.dumps(
            {
                "type": "https://api.docflow.com.br/errors/request-body",
                "title": "Requisição inválida",
                "status": status_code,
                "detail": detail,
                "request_id": request_id,
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/problem+json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                existing = {name.lower() for name, _ in headers}
                security_headers = list(SECURITY_HEADERS)
                if scope.get("scheme") == "https":
                    security_headers.append(
                        (b"strict-transport-security", b"max-age=31536000")
                    )
                headers.extend(
                    (name, value)
                    for name, value in security_headers
                    if name not in existing
                )
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_security_headers)
