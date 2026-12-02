from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from docflow.core.config import Settings
from docflow.core.middleware import RequestBodyLimitMiddleware
from docflow.main import create_app

WEB_ORIGIN = "https://app.docflow.test"


def test_security_headers_are_added_to_https_responses() -> None:
    client = TestClient(
        create_app(
            Settings(
                database_url="sqlite:///:memory:",
                cors_allowed_origins=[WEB_ORIGIN],
            )
        ),
        base_url="https://testserver",
    )

    response = client.get("/health", headers={"Origin": WEB_ORIGIN})

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"] == "camera=(), geolocation=()"
    assert response.headers["strict-transport-security"] == "max-age=31536000"
    assert response.headers["access-control-allow-origin"] == WEB_ORIGIN


def test_oversized_content_length_returns_problem_with_cors_and_security_headers() -> None:
    client = TestClient(
        create_app(
            Settings(
                database_url="sqlite:///:memory:",
                cors_allowed_origins=[WEB_ORIGIN],
                max_request_body_bytes=8,
            )
        )
    )

    response = client.post(
        "/api/v1/auth/login",
        content=b"123456789",
        headers={"Origin": WEB_ORIGIN, "X-Request-ID": "oversized"},
    )

    assert response.status_code == 413
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["x-request-id"] == "oversized"
    assert response.headers["access-control-allow-origin"] == WEB_ORIGIN
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.json()["request_id"] == "oversized"


@pytest.mark.asyncio
async def test_chunked_request_body_is_limited() -> None:
    messages = iter(
        [
            {"type": "http.request", "body": b"123", "more_body": True},
            {"type": "http.request", "body": b"456", "more_body": False},
        ]
    )
    sent: list[Message] = []

    async def receive() -> Message:
        return next(messages)

    async def send(message: Message) -> None:
        sent.append(message)

    async def consume_body(scope: Scope, receive: Receive, send: Send) -> None:
        while True:
            message = await receive()
            if not message.get("more_body", False):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    middleware = RequestBodyLimitMiddleware(consume_body, max_body_bytes=5)
    await middleware(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/echo",
            "raw_path": b"/echo",
            "query_string": b"",
            "root_path": "",
            "headers": [],
            "client": ("test", 123),
            "server": ("test", 80),
            "state": {"request_id": "chunked"},
        },
        receive,
        send,
    )

    assert sent[0]["status"] == 413
    response_body = sent[1]["body"]
    assert isinstance(response_body, bytes)
    assert json.loads(response_body)["request_id"] == "chunked"


@pytest.mark.parametrize(
    "origin",
    [
        "https://*.example.com",
        "ftp://app.example.com",
        "https://app.example.com/path",
        "https://user@app.example.com",
        "https://app.example.com:invalid",
        "null",
    ],
)
def test_invalid_cors_origins_are_rejected(origin: str) -> None:
    with pytest.raises(ValueError):
        Settings(cors_allowed_origins=[origin])
