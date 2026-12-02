from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from docflow.api.routers.auth import get_current_user
from docflow.domain.audit import AuditLog
from docflow.infra.database.audit_repository import AuditLogRepository
from docflow.infra.database.models import Base, InstitutionModel, UserModel
from docflow.infra.database.session import get_db_session
from docflow.main import create_app


def _user(user_id: str, institution_id: str, role: str) -> UserModel:
    return UserModel(
        id=user_id,
        institution_id=institution_id,
        name=user_id,
        email=f"{user_id}@example.com",
        password_hash="x",
        role=role,
        status="ACTIVE",
    )


ADMIN_A = _user("admin-a", "tenant-a", "ADMIN")
ADMIN_B = _user("admin-b", "tenant-b", "ADMIN")
EMPLOYEE_A = _user("employee-a", "tenant-a", "EMPLOYEE")


@dataclass
class AuditContext:
    client: TestClient
    engine: Engine
    current: dict[str, UserModel | None]

    def login_as(self, user: UserModel | None) -> None:
        self.current["user"] = user

    def record(self, institution_id: str, action: str, resource_type: str, **extra: object) -> str:
        with Session(self.engine) as session:
            log = AuditLogRepository(session, institution_id).record(
                AuditLog(
                    institution_id=institution_id,
                    action=action,
                    resource_type=resource_type,
                    **extra,  # type: ignore[arg-type]
                )
            )
            session.commit()
            return log.id


@pytest.fixture
def ctx() -> Generator[AuditContext, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    def override_session() -> Generator[Session, None, None]:
        with Session(engine) as session:
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise

    current: dict[str, UserModel | None] = {"user": ADMIN_A}

    def override_current_user() -> UserModel:
        user = current["user"]
        if user is None:
            # Mesmo comportamento de `get_current_user` sem token válido.
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Não autenticado")
        return user

    app = create_app()
    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user

    with Session(engine) as session:
        session.add_all(
            [
                InstitutionModel(
                    id="tenant-a",
                    name="Instituição A",
                    institution_type="SCHOOL",
                    cnpj="11222333000181",
                    email="inst_a@example.com",
                ),
                InstitutionModel(
                    id="tenant-b",
                    name="Instituição B",
                    institution_type="SCHOOL",
                    cnpj="22333444000192",
                    email="inst_b@example.com",
                ),
            ]
        )
        session.commit()

    with TestClient(app) as client:
        yield AuditContext(client=client, engine=engine, current=current)


def test_audit_requires_authentication_and_ignores_tenant_header() -> None:
    # Sem override de usuário: a rota real exige Bearer token, e o cabeçalho não basta.
    app = create_app()
    with TestClient(app) as client:
        response = client.get("/api/v1/audit", headers={"X-Institution-ID": "tenant-a"})
        assert response.status_code == 401
        response = client.get("/api/v1/audit/qualquer", headers={"X-Tenant-ID": "tenant-a"})
        assert response.status_code == 401


def test_audit_unauthenticated_returns_401(ctx: AuditContext) -> None:
    ctx.login_as(None)
    assert ctx.client.get("/api/v1/audit").status_code == 401


def test_audit_is_admin_only(ctx: AuditContext) -> None:
    ctx.login_as(EMPLOYEE_A)
    assert ctx.client.get("/api/v1/audit").status_code == 403
    log_id = ctx.record("tenant-a", "login", "auth")
    assert ctx.client.get(f"/api/v1/audit/{log_id}").status_code == 403


def test_audit_has_no_write_route(ctx: AuditContext) -> None:
    # Eventos são gravados só pelos casos de uso do servidor; o cliente nunca os cria.
    response = ctx.client.post("/api/v1/audit", json={"action": "login", "resource_type": "auth"})
    assert response.status_code == 405
    for method in ("put", "patch", "delete"):
        assert getattr(ctx.client, method)("/api/v1/audit").status_code == 405
        assert getattr(ctx.client, method)("/api/v1/audit/some-id").status_code == 405


def test_get_audit_logs_empty(ctx: AuditContext) -> None:
    response = ctx.client.get("/api/v1/audit")
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []
    assert data["total"] == 0
    assert data["page"] == 1
    assert data["page_size"] == 20
    assert data["total_pages"] == 0


def test_get_audit_log_detail(ctx: AuditContext) -> None:
    log_id = ctx.record(
        "tenant-a",
        "login",
        "auth",
        user_id="user-123",
        details={"device": "browser"},
        ip_address="203.0.113.195",
    )
    response = ctx.client.get(f"/api/v1/audit/{log_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == log_id
    assert body["institution_id"] == "tenant-a"
    assert body["details"] == {"device": "browser"}
    assert body["ip_address"] == "203.0.113.195"


def test_audit_logs_filters_and_pagination(ctx: AuditContext) -> None:
    ctx.record("tenant-a", "login", "auth", user_id="u1")
    ctx.record("tenant-a", "upload", "media", user_id="u1")
    ctx.record("tenant-a", "doc_create", "document", user_id="u2")
    ctx.record("tenant-a", "doc_edit", "document", user_id="u2")

    res = ctx.client.get("/api/v1/audit?action=upload")
    assert res.status_code == 200
    assert res.json()["total"] == 1
    assert res.json()["items"][0]["action"] == "upload"

    assert ctx.client.get("/api/v1/audit?resource_type=document").json()["total"] == 2
    assert ctx.client.get("/api/v1/audit?user_id=u1").json()["total"] == 2

    res = ctx.client.get("/api/v1/audit?page=1&page_size=2")
    assert len(res.json()["items"]) == 2
    assert res.json()["total"] == 4
    assert res.json()["total_pages"] == 2


def test_audit_api_strict_multi_tenant_isolation(ctx: AuditContext) -> None:
    log_a_id = ctx.record("tenant-a", "upload", "media")
    log_b_id = ctx.record("tenant-b", "approve", "document")

    ctx.login_as(ADMIN_A)
    list_a = ctx.client.get("/api/v1/audit", headers={"X-Institution-ID": "tenant-b"})
    assert list_a.status_code == 200
    # O cabeçalho é ignorado: o tenant vem do usuário autenticado.
    assert [item["id"] for item in list_a.json()["items"]] == [log_a_id]
    assert ctx.client.get(f"/api/v1/audit/{log_b_id}").status_code == 404
    assert ctx.client.get("/api/v1/audit?institution_id=tenant-b").status_code == 403

    ctx.login_as(ADMIN_B)
    list_b = ctx.client.get("/api/v1/audit")
    assert [item["id"] for item in list_b.json()["items"]] == [log_b_id]


def test_db_session_dependency() -> None:
    from docflow.core.config import Settings
    from docflow.infra.database.session import get_engine

    settings = Settings(database_url="sqlite:///:memory:")
    gen = get_db_session(settings)
    session = next(gen)
    assert session is not None
    try:
        next(gen)
    except StopIteration:
        pass

    eng1 = get_engine("sqlite:///:memory:")
    eng2 = get_engine("sqlite:///:memory:")
    assert eng1 is eng2


def test_audit_logs_period_filter_via_api(ctx: AuditContext) -> None:
    ctx.record("tenant-a", "login", "auth", created_at=datetime(2026, 5, 1, 12, tzinfo=UTC))
    ctx.record("tenant-a", "login", "auth", created_at=datetime(2026, 5, 10, 12, tzinfo=UTC))

    res = ctx.client.get(
        "/api/v1/audit?start_date=2026-05-04T00:00:00Z&end_date=2026-05-06T23:59:59Z"
    )
    assert res.status_code == 200
    assert res.json()["total"] == 0

    res2 = ctx.client.get(
        "/api/v1/audit?start_date=2026-05-01T00:00:00Z&end_date=2026-05-02T23:59:59Z"
    )
    assert res2.status_code == 200
    assert res2.json()["total"] == 1
