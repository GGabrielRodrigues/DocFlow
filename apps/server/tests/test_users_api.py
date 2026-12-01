from collections.abc import Generator
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from docflow.api.authorization import require_permission, require_role
from docflow.api.routers.auth import (
    get_rate_limiter,
    get_session_store,
    get_token_manager,
)
from docflow.api.routers.users import get_email_service
from docflow.application.email_service import EmailNotificationService
from docflow.core.config import Settings, get_settings
from docflow.domain.users import Permission, Role
from docflow.infra.auth.hasher import PasswordHasher
from docflow.infra.auth.rate_limiter import LoginRateLimiter
from docflow.infra.auth.redis_session import RedisSessionStore
from docflow.infra.auth.tokens import TokenManager
from docflow.infra.database.models import AuditLogModel, Base, InstitutionModel, UserModel
from docflow.infra.database.session import get_db_session
from docflow.infra.email.memory import InMemoryEmailSender
from docflow.main import create_app

ALPHA = "11111111-1111-4111-8111-111111111111"
BETA = "22222222-2222-4222-8222-222222222222"
ADMIN_ID = "aaaaaaaa-0000-4000-8000-000000000001"
EMPLOYEE_ID = "aaaaaaaa-0000-4000-8000-000000000002"
INACTIVE_ID = "aaaaaaaa-0000-4000-8000-000000000003"
BETA_ADMIN_ID = "bbbbbbbb-0000-4000-8000-000000000001"


@dataclass
class UsersFixture:
    client: TestClient
    app: FastAPI
    session: Session
    emails: InMemoryEmailSender
    tokens: TokenManager

    def headers(self, user_id: str) -> dict[str, str]:
        user = self.session.get(UserModel, user_id)
        assert user is not None
        token = self.tokens.create_access_token(
            user_id=user.id,
            institution_id=user.institution_id,
            role=user.role,
            email=user.email,
        )
        return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def ctx() -> Generator[UsersFixture, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    settings = Settings(
        database_url="sqlite:///:memory:",
        jwt_secret_key="users-test-secret-key-0123456789012345678901",
        jwt_algorithm="HS256",
    )
    emails = InMemoryEmailSender()
    session_store = RedisSessionStore(force_memory=True)
    rate_limiter = LoginRateLimiter(force_memory=True)
    tokens = TokenManager(secret_key=settings.jwt_secret_key, algorithm="HS256")

    def override_session() -> Generator[Session, None, None]:
        with Session(engine) as s:
            try:
                yield s
                s.commit()
            except Exception:
                s.rollback()
                raise

    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_session_store] = lambda: session_store
    app.dependency_overrides[get_rate_limiter] = lambda: rate_limiter
    app.dependency_overrides[get_token_manager] = lambda: tokens
    app.dependency_overrides[get_email_service] = lambda: EmailNotificationService(emails)

    hasher = PasswordHasher()
    with Session(engine, expire_on_commit=False) as session:
        session.add_all(
            [
                InstitutionModel(
                    id=ALPHA,
                    name="Escola Alfa",
                    institution_type="SCHOOL",
                    cnpj="11222333000181",
                    email="alfa@exemplo.org",
                ),
                InstitutionModel(
                    id=BETA,
                    name="Escola Beta",
                    institution_type="SCHOOL",
                    cnpj="22333444000192",
                    email="beta@exemplo.org",
                ),
                UserModel(
                    id=ADMIN_ID,
                    institution_id=ALPHA,
                    name="Ana Admin",
                    email="ana@alfa.org",
                    password_hash=hasher.hash("senha-admin-123"),
                    role="ADMIN",
                    status="ACTIVE",
                ),
                UserModel(
                    id=EMPLOYEE_ID,
                    institution_id=ALPHA,
                    name="Bruno Funcionario",
                    email="bruno@alfa.org",
                    password_hash=hasher.hash("senha-bruno-123"),
                    role="EMPLOYEE",
                    status="ACTIVE",
                ),
                UserModel(
                    id=INACTIVE_ID,
                    institution_id=ALPHA,
                    name="Carla Inativa",
                    email="carla@alfa.org",
                    password_hash=hasher.hash("senha-carla-123"),
                    role="ADMIN",
                    status="INACTIVE",
                ),
                UserModel(
                    id=BETA_ADMIN_ID,
                    institution_id=BETA,
                    name="Beto Beta",
                    email="beto@beta.org",
                    password_hash=hasher.hash("senha-beto-123"),
                    role="ADMIN",
                    status="ACTIVE",
                ),
            ]
        )
        session.commit()
        with TestClient(app) as client:
            yield UsersFixture(client, app, session, emails, tokens)


# ---------------------------------------------------------------------------
# require_role / require_permission
# ---------------------------------------------------------------------------


def _add_probe_routes(app: FastAPI) -> None:
    @app.get("/probe/admin", dependencies=[Depends(require_role(Role.ADMIN))])
    def admin_only() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/probe/any", dependencies=[Depends(require_role(Role.ADMIN, Role.EMPLOYEE))])
    def any_role() -> dict[str, bool]:
        return {"ok": True}

    @app.get(
        "/probe/upload",
        dependencies=[Depends(require_permission(Permission.UPLOAD_MEDIA))],
    )
    def upload() -> dict[str, bool]:
        return {"ok": True}

    @app.get(
        "/probe/audit",
        dependencies=[Depends(require_permission(Permission.VIEW_AUDIT))],
    )
    def audit() -> dict[str, bool]:
        return {"ok": True}


def test_require_role_allows_listed_roles_and_rejects_others(ctx: UsersFixture) -> None:
    _add_probe_routes(ctx.app)

    assert ctx.client.get("/probe/admin", headers=ctx.headers(ADMIN_ID)).status_code == 200
    assert ctx.client.get("/probe/admin", headers=ctx.headers(EMPLOYEE_ID)).status_code == 403
    assert ctx.client.get("/probe/any", headers=ctx.headers(EMPLOYEE_ID)).status_code == 200
    assert ctx.client.get("/probe/admin").status_code == 401


def test_require_permission_uses_role_permission_matrix(ctx: UsersFixture) -> None:
    _add_probe_routes(ctx.app)

    assert ctx.client.get("/probe/upload", headers=ctx.headers(EMPLOYEE_ID)).status_code == 200
    assert ctx.client.get("/probe/audit", headers=ctx.headers(EMPLOYEE_ID)).status_code == 403
    assert ctx.client.get("/probe/audit", headers=ctx.headers(ADMIN_ID)).status_code == 200


def test_authorization_uses_current_role_not_stale_token(ctx: UsersFixture) -> None:
    _add_probe_routes(ctx.app)
    stale_headers = ctx.headers(ADMIN_ID)
    user = ctx.session.get(UserModel, ADMIN_ID)
    assert user is not None
    user.role = "EMPLOYEE"
    ctx.session.commit()

    assert ctx.client.get("/probe/admin", headers=stale_headers).status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/users
# ---------------------------------------------------------------------------


def test_list_users_returns_only_current_institution(ctx: UsersFixture) -> None:
    response = ctx.client.get("/api/v1/users", headers=ctx.headers(ADMIN_ID))

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total_pages"] == 1
    emails = {item["email"] for item in body["items"]}
    assert emails == {"ana@alfa.org", "bruno@alfa.org", "carla@alfa.org"}
    assert all("password_hash" not in item for item in body["items"])


def test_list_users_filters_by_role_status_and_search(ctx: UsersFixture) -> None:
    headers = ctx.headers(ADMIN_ID)

    by_role = ctx.client.get("/api/v1/users", params={"role": "employee"}, headers=headers)
    by_status = ctx.client.get("/api/v1/users", params={"status": "INACTIVE"}, headers=headers)
    by_search = ctx.client.get("/api/v1/users", params={"search": "BRUNO"}, headers=headers)

    assert [u["id"] for u in by_role.json()["items"]] == [EMPLOYEE_ID]
    assert [u["id"] for u in by_status.json()["items"]] == [INACTIVE_ID]
    assert [u["id"] for u in by_search.json()["items"]] == [EMPLOYEE_ID]


def test_list_users_paginates_and_sorts(ctx: UsersFixture) -> None:
    response = ctx.client.get(
        "/api/v1/users",
        params={"page": 2, "page_size": 2, "sort_by": "name", "sort_order": "asc"},
        headers=ctx.headers(ADMIN_ID),
    )

    body = response.json()
    assert response.status_code == 200
    assert body["total"] == 3
    assert body["total_pages"] == 2
    assert [u["name"] for u in body["items"]] == ["Carla Inativa"]


def test_list_users_rejects_invalid_filters(ctx: UsersFixture) -> None:
    headers = ctx.headers(ADMIN_ID)

    assert (
        ctx.client.get("/api/v1/users", params={"role": "ROOT"}, headers=headers).status_code == 422
    )
    assert (
        ctx.client.get(
            "/api/v1/users", params={"sort_by": "password_hash"}, headers=headers
        ).status_code
        == 422
    )
    assert (
        ctx.client.get("/api/v1/users", params={"page_size": 101}, headers=headers).status_code
        == 422
    )


def test_employee_cannot_manage_users(ctx: UsersFixture) -> None:
    headers = ctx.headers(EMPLOYEE_ID)

    assert ctx.client.get("/api/v1/users", headers=headers).status_code == 403
    assert (
        ctx.client.post(
            "/api/v1/users",
            json={"name": "X", "email": "x@alfa.org", "role": "EMPLOYEE"},
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        ctx.client.patch(
            f"/api/v1/users/{EMPLOYEE_ID}", json={"role": "ADMIN"}, headers=headers
        ).status_code
        == 403
    )


def test_users_endpoints_require_authentication(ctx: UsersFixture) -> None:
    assert ctx.client.get("/api/v1/users").status_code == 401


# ---------------------------------------------------------------------------
# POST /api/v1/users
# ---------------------------------------------------------------------------


def test_admin_creates_user_and_invitation_lets_them_set_password(ctx: UsersFixture) -> None:
    response = ctx.client.post(
        "/api/v1/users",
        json={"name": "  Diego Novo ", "email": "Diego@Alfa.org", "role": "employee"},
        headers=ctx.headers(ADMIN_ID),
    )

    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "Diego Novo"
    assert created["email"] == "diego@alfa.org"
    assert created["role"] == "EMPLOYEE"
    assert created["status"] == "ACTIVE"
    assert created["institution_id"] == ALPHA

    assert len(ctx.emails.sent_messages) == 1
    invitation = ctx.emails.sent_messages[0]
    assert [recipient.email for recipient in invitation.recipients] == ["diego@alfa.org"]
    assert "Escola Alfa" in invitation.body_text
    invite_url = next(word for word in invitation.body_text.split() if "token=" in word)
    token = parse_qs(urlparse(invite_url).query)["token"][0]

    login_before = ctx.client.post(
        "/api/v1/auth/login", json={"email": "diego@alfa.org", "password": "senha-diego-123"}
    )
    assert login_before.status_code == 401

    reset = ctx.client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "senha-diego-123"},
    )
    assert reset.status_code == 200
    login_after = ctx.client.post(
        "/api/v1/auth/login", json={"email": "diego@alfa.org", "password": "senha-diego-123"}
    )
    assert login_after.status_code == 200


def test_create_user_records_audit_event(ctx: UsersFixture) -> None:
    response = ctx.client.post(
        "/api/v1/users",
        json={"name": "Eva", "email": "eva@alfa.org", "role": "ADMIN"},
        headers=ctx.headers(ADMIN_ID),
    )

    log = ctx.session.scalar(
        select(AuditLogModel).where(AuditLogModel.resource_id == response.json()["id"])
    )
    assert log is not None
    assert log.action == "user_create"
    assert log.user_id == ADMIN_ID
    assert log.institution_id == ALPHA


def test_create_user_rejects_duplicate_email_even_in_other_institution(ctx: UsersFixture) -> None:
    same_tenant = ctx.client.post(
        "/api/v1/users",
        json={"name": "Outro", "email": "BRUNO@alfa.org", "role": "EMPLOYEE"},
        headers=ctx.headers(ADMIN_ID),
    )
    other_tenant = ctx.client.post(
        "/api/v1/users",
        json={"name": "Outro", "email": "bruno@alfa.org", "role": "EMPLOYEE"},
        headers=ctx.headers(BETA_ADMIN_ID),
    )

    assert same_tenant.status_code == 409
    assert other_tenant.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "Sem Perfil", "email": "a@alfa.org", "role": "ROOT"},
        {"name": "   ", "email": "a@alfa.org", "role": "EMPLOYEE"},
        {"name": "Email Ruim", "email": "nao-e-email", "role": "EMPLOYEE"},
        {"email": "a@alfa.org", "role": "EMPLOYEE"},
    ],
)
def test_create_user_validates_payload(ctx: UsersFixture, payload: dict[str, str]) -> None:
    response = ctx.client.post("/api/v1/users", json=payload, headers=ctx.headers(ADMIN_ID))

    assert response.status_code == 422


def test_create_user_ignores_institution_from_body(ctx: UsersFixture) -> None:
    response = ctx.client.post(
        "/api/v1/users",
        json={"name": "Fabio", "email": "fabio@x.org", "role": "EMPLOYEE", "institution_id": BETA},
        headers=ctx.headers(ADMIN_ID),
    )

    assert response.status_code == 201
    assert response.json()["institution_id"] == ALPHA


def test_create_user_succeeds_even_if_invitation_email_fails(ctx: UsersFixture) -> None:
    ctx.emails.should_fail = True

    response = ctx.client.post(
        "/api/v1/users",
        json={"name": "Gil", "email": "gil@alfa.org", "role": "EMPLOYEE"},
        headers=ctx.headers(ADMIN_ID),
    )

    assert response.status_code == 201


# ---------------------------------------------------------------------------
# PATCH /api/v1/users/{user_id}
# ---------------------------------------------------------------------------


def test_admin_updates_name_role_and_status(ctx: UsersFixture) -> None:
    response = ctx.client.patch(
        f"/api/v1/users/{EMPLOYEE_ID}",
        json={"name": "Bruno Promovido", "role": "ADMIN"},
        headers=ctx.headers(ADMIN_ID),
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Bruno Promovido"
    assert response.json()["role"] == "ADMIN"

    log = ctx.session.scalar(
        select(AuditLogModel).where(
            AuditLogModel.resource_id == EMPLOYEE_ID, AuditLogModel.action == "user_update"
        )
    )
    assert log is not None
    assert log.details["changes"]["role"] == {"from": "EMPLOYEE", "to": "ADMIN"}


def test_inactivated_user_keeps_record_but_cannot_authenticate(ctx: UsersFixture) -> None:
    employee_headers = ctx.headers(EMPLOYEE_ID)

    response = ctx.client.patch(
        f"/api/v1/users/{EMPLOYEE_ID}",
        json={"status": "INACTIVE"},
        headers=ctx.headers(ADMIN_ID),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "INACTIVE"
    login = ctx.client.post(
        "/api/v1/auth/login", json={"email": "bruno@alfa.org", "password": "senha-bruno-123"}
    )
    assert login.status_code == 403
    assert ctx.client.get("/api/v1/auth/me", headers=employee_headers).status_code == 403
    assert ctx.session.get(UserModel, EMPLOYEE_ID) is not None


def test_cannot_inactivate_last_active_admin(ctx: UsersFixture) -> None:
    response = ctx.client.patch(
        f"/api/v1/users/{ADMIN_ID}",
        json={"status": "INACTIVE"},
        headers=ctx.headers(ADMIN_ID),
    )

    assert response.status_code == 422
    assert "administrador" in response.json()["detail"]
    user = ctx.session.get(UserModel, ADMIN_ID)
    ctx.session.refresh(user)
    assert user is not None and user.status == "ACTIVE"


def test_cannot_demote_last_active_admin(ctx: UsersFixture) -> None:
    response = ctx.client.patch(
        f"/api/v1/users/{ADMIN_ID}",
        json={"role": "EMPLOYEE"},
        headers=ctx.headers(ADMIN_ID),
    )

    assert response.status_code == 422


def test_admin_can_step_down_when_another_admin_is_active(ctx: UsersFixture) -> None:
    headers = ctx.headers(ADMIN_ID)
    promote = ctx.client.patch(
        f"/api/v1/users/{INACTIVE_ID}", json={"status": "ACTIVE"}, headers=headers
    )
    step_down = ctx.client.patch(
        f"/api/v1/users/{ADMIN_ID}", json={"role": "EMPLOYEE"}, headers=headers
    )

    assert promote.status_code == 200
    assert step_down.status_code == 200
    assert step_down.json()["role"] == "EMPLOYEE"


def test_other_institution_admins_do_not_count_for_last_admin_rule(ctx: UsersFixture) -> None:
    response = ctx.client.patch(
        f"/api/v1/users/{BETA_ADMIN_ID}",
        json={"status": "INACTIVE"},
        headers=ctx.headers(BETA_ADMIN_ID),
    )

    assert response.status_code == 422


def test_cannot_update_user_from_other_institution(ctx: UsersFixture) -> None:
    response = ctx.client.patch(
        f"/api/v1/users/{BETA_ADMIN_ID}",
        json={"name": "Invasor"},
        headers=ctx.headers(ADMIN_ID),
    )

    assert response.status_code == 404


def test_update_unknown_user_returns_404(ctx: UsersFixture) -> None:
    response = ctx.client.patch(
        "/api/v1/users/99999999-9999-4999-8999-999999999999",
        json={"name": "Ninguem"},
        headers=ctx.headers(ADMIN_ID),
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [{"role": "ROOT"}, {"status": "DELETED"}, {"name": "  "}, {}],
)
def test_update_user_validates_payload(ctx: UsersFixture, payload: dict[str, str]) -> None:
    response = ctx.client.patch(
        f"/api/v1/users/{EMPLOYEE_ID}", json=payload, headers=ctx.headers(ADMIN_ID)
    )

    assert response.status_code == 422
