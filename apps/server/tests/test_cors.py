import pytest
from fastapi.testclient import TestClient

from docflow.core.config import Settings
from docflow.main import create_app

WEB_ORIGIN = "https://app.docflow.test"


def _client(**overrides: object) -> TestClient:
    settings = Settings(cors_allowed_origins=[WEB_ORIGIN], **overrides)  # type: ignore[arg-type]
    return TestClient(create_app(settings))


def _preflight(client: TestClient, origin: str, method: str = "POST") -> dict[str, str]:
    response = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type,x-request-id",
        },
    )
    assert response.status_code in (200, 400)
    return dict(response.headers)


def test_preflight_from_allowed_origin_is_accepted() -> None:
    headers = _preflight(_client(), WEB_ORIGIN, "PATCH")

    assert headers["access-control-allow-origin"] == WEB_ORIGIN
    assert "PATCH" in headers["access-control-allow-methods"]
    allowed_headers = headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed_headers
    assert "x-request-id" in allowed_headers
    assert "access-control-allow-credentials" not in headers


def test_preflight_from_unknown_origin_is_rejected() -> None:
    headers = _preflight(_client(), "https://evil.example")

    assert "access-control-allow-origin" not in headers


def test_simple_response_exposes_request_id_to_allowed_origin() -> None:
    response = _client().get("/health", headers={"Origin": WEB_ORIGIN})

    assert response.headers["access-control-allow-origin"] == WEB_ORIGIN
    exposed = response.headers["access-control-expose-headers"].lower()
    assert "x-request-id" in exposed
    assert "retry-after" in exposed


def test_error_responses_also_carry_cors_headers() -> None:
    response = _client().get("/api/v1/users", headers={"Origin": WEB_ORIGIN})

    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == WEB_ORIGIN


def test_default_origins_cover_local_vite_dev_server() -> None:
    assert "http://localhost:8443" in Settings().cors_allowed_origins


def test_origins_can_be_configured_as_comma_separated_env_var(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOCFLOW_CORS_ALLOWED_ORIGINS", " https://a.example , https://b.example/ ,")

    assert Settings().cors_allowed_origins == ["https://a.example", "https://b.example"]


def test_wildcard_origin_is_rejected() -> None:
    with pytest.raises(ValueError):
        Settings(cors_allowed_origins=["*"])


def test_unhandled_errors_return_problem_details_with_cors_headers() -> None:
    app = create_app(Settings(cors_allowed_origins=[WEB_ORIGIN]))

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("falha inesperada")

    response = TestClient(app, raise_server_exceptions=False).get(
        "/boom", headers={"Origin": WEB_ORIGIN, "X-Request-ID": "req-123"}
    )

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == WEB_ORIGIN
    assert response.headers["x-request-id"] == "req-123"
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["request_id"] == "req-123"
