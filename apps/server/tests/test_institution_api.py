"""BE-26: consulta e edição dos dados cadastrais da instituição (`/api/v1/institution`)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.core.config import Settings
from docflow.infra.database.models import AuditLogModel, InstitutionModel, UserModel
from docflow.infra.database.session import create_session_factory
from docflow.main import create_app

ALPHA = "11111111-1111-4111-8111-111111111111"
BETA = "22222222-2222-4222-8222-222222222222"
ALPHA_ADMIN = "aaaaaaaa-0000-4000-8000-000000000001"
ALPHA_EMPLOYEE = "aaaaaaaa-0000-4000-8000-000000000002"
BETA_ADMIN = "bbbbbbbb-0000-4000-8000-000000000001"


@dataclass
class InstitutionFixture:
    client: TestClient
    factory: sessionmaker[Session]
    act_as: Callable[[str], None]

    def institution(self, institution_id: str) -> InstitutionModel:
        with self.factory() as session:
            institution = session.get(InstitutionModel, institution_id)
            assert institution is not None
            return institution

    def audit_events(self, institution_id: str) -> list[AuditLogModel]:
        with self.factory() as session:
            return list(
                session.scalars(
                    select(AuditLogModel).where(
                        AuditLogModel.institution_id == institution_id,
                        AuditLogModel.action == "institution_update",
                    )
                )
            )


@pytest.fixture
def ctx(tmp_path: Path) -> InstitutionFixture:
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'institution.db').resolve().as_posix()}"
    )
    app = create_app(settings)
    factory = create_session_factory(settings)
    users = {
        ALPHA_ADMIN: UserModel(
            id=ALPHA_ADMIN,
            institution_id=ALPHA,
            name="Ana Admin",
            email="ana@alfa.org",
            password_hash="test",
            role="ADMIN",
            status="ACTIVE",
        ),
        ALPHA_EMPLOYEE: UserModel(
            id=ALPHA_EMPLOYEE,
            institution_id=ALPHA,
            name="Bruno Funcionário",
            email="bruno@alfa.org",
            password_hash="test",
            role="EMPLOYEE",
            status="ACTIVE",
        ),
        BETA_ADMIN: UserModel(
            id=BETA_ADMIN,
            institution_id=BETA,
            name="Bia Admin",
            email="bia@beta.org",
            password_hash="test",
            role="ADMIN",
            status="ACTIVE",
        ),
    }
    with factory() as session:
        session.add_all(
            [
                InstitutionModel(
                    id=ALPHA,
                    name="Escola Alfa",
                    institution_type="SCHOOL",
                    cnpj="11222333000181",
                    email="alfa@exemplo.org",
                    phone="(11) 4000-0000",
                    address="Rua A, 1",
                ),
                InstitutionModel(
                    id=BETA,
                    name="Escola Beta",
                    institution_type="SCHOOL",
                    cnpj="22333444000192",
                    email="beta@exemplo.org",
                ),
            ]
        )
        session.flush()
        session.add_all(list(users.values()))
        session.commit()
        for user in users.values():
            session.expunge(user)

    current = {"user": users[ALPHA_ADMIN]}
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    def act_as(user_id: str) -> None:
        current["user"] = users[user_id]

    return InstitutionFixture(client=TestClient(app), factory=factory, act_as=act_as)


def test_any_member_reads_own_institution(ctx: InstitutionFixture) -> None:
    ctx.act_as(ALPHA_EMPLOYEE)

    response = ctx.client.get("/api/v1/institution")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == ALPHA
    assert body["name"] == "Escola Alfa"
    assert body["cnpj"] == "11222333000181"
    assert body["institution_type"] == "SCHOOL"
    assert body["phone"] == "(11) 4000-0000"
    assert body["ai_processing_enabled"] is False
    assert body["allow_author_self_approval"] is False
    assert "created_at" in body


def test_reflects_ai_consent_and_approval_policy(ctx: InstitutionFixture) -> None:
    assert (
        ctx.client.patch(
            "/api/v1/institutions/ai-processing-consent", json={"enabled": True}
        ).status_code
        == 200
    )
    assert (
        ctx.client.patch(
            "/api/v1/institutions/document-approval-policy",
            json={"allow_author_self_approval": True},
        ).status_code
        == 200
    )

    body = ctx.client.get("/api/v1/institution").json()

    assert body["ai_processing_enabled"] is True
    assert body["allow_author_self_approval"] is True


def test_admin_updates_profile_and_audits_changes(ctx: InstitutionFixture) -> None:
    response = ctx.client.patch(
        "/api/v1/institution",
        json={
            "name": "  Escola Alfa Integral ",
            "email": "Secretaria@Alfa.org",
            "phone": "",
            "address": "Av. Central, 100",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Escola Alfa Integral"
    assert body["email"] == "secretaria@alfa.org"
    assert body["phone"] is None
    assert body["address"] == "Av. Central, 100"
    assert body["cnpj"] == "11222333000181"

    stored = ctx.institution(ALPHA)
    assert stored.name == "Escola Alfa Integral"
    assert stored.phone is None

    [event] = ctx.audit_events(ALPHA)
    assert event.user_id == ALPHA_ADMIN
    assert event.resource_type == "institution"
    assert event.resource_id == ALPHA
    assert event.details["changes"] == {
        "name": {"from": "Escola Alfa", "to": "Escola Alfa Integral"},
        "email": {"from": "alfa@exemplo.org", "to": "secretaria@alfa.org"},
        "phone": {"from": "(11) 4000-0000", "to": None},
        "address": {"from": "Rua A, 1", "to": "Av. Central, 100"},
    }


def test_partial_update_keeps_other_fields_and_skips_audit_without_changes(
    ctx: InstitutionFixture,
) -> None:
    unchanged = ctx.client.patch("/api/v1/institution", json={"name": "Escola Alfa"})
    assert unchanged.status_code == 200
    assert ctx.audit_events(ALPHA) == []

    response = ctx.client.patch("/api/v1/institution", json={"phone": "(11) 5000-0000"})

    assert response.status_code == 200
    assert response.json()["phone"] == "(11) 5000-0000"
    assert response.json()["address"] == "Rua A, 1"
    assert len(ctx.audit_events(ALPHA)) == 1


def test_employee_cannot_update_institution(ctx: InstitutionFixture) -> None:
    ctx.act_as(ALPHA_EMPLOYEE)

    response = ctx.client.patch("/api/v1/institution", json={"name": "Outra"})

    assert response.status_code == 403
    assert "administradores" in response.json()["detail"]
    assert ctx.institution(ALPHA).name == "Escola Alfa"
    assert ctx.audit_events(ALPHA) == []


@pytest.mark.parametrize(
    "payload",
    [
        {"cnpj": "22333444000192"},
        {"institution_type": "HOSPITAL"},
        {"name": "   "},
        {"name": None},
        {"email": "sem-arroba"},
        {"email": None},
        {"phone": "9" * 51},
    ],
)
def test_rejects_invalid_or_immutable_fields(
    ctx: InstitutionFixture, payload: dict[str, object]
) -> None:
    response = ctx.client.patch("/api/v1/institution", json=payload)

    assert response.status_code == 422
    stored = ctx.institution(ALPHA)
    assert stored.cnpj == "11222333000181"
    assert stored.institution_type == "SCHOOL"
    assert stored.name == "Escola Alfa"
    assert ctx.audit_events(ALPHA) == []


def test_institutions_are_isolated(ctx: InstitutionFixture) -> None:
    ctx.act_as(BETA_ADMIN)

    assert ctx.client.get("/api/v1/institution").json()["id"] == BETA
    response = ctx.client.patch("/api/v1/institution", json={"name": "Escola Beta Nova"})

    assert response.status_code == 200
    assert ctx.institution(BETA).name == "Escola Beta Nova"
    assert ctx.institution(ALPHA).name == "Escola Alfa"
    assert ctx.audit_events(ALPHA) == []
    assert len(ctx.audit_events(BETA)) == 1


def test_requires_authentication(tmp_path: Path) -> None:
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'anon.db').resolve().as_posix()}")
    client = TestClient(create_app(settings))

    assert client.get("/api/v1/institution").status_code == 401
    assert client.patch("/api/v1/institution", json={"name": "X"}).status_code == 401


# Cotas (BE-20) -------------------------------------------------------------------------

GIB = 1024**3


def test_admin_sets_quotas_in_usage_units_and_audits(ctx: InstitutionFixture) -> None:
    response = ctx.client.patch(
        "/api/v1/institution",
        json={
            "quota_transcription_minutes": 1200,
            "quota_llm_tokens": 2_000_000,
            "quota_storage_bytes": 5 * GIB,
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["quota_transcription_minutes"] == 1200
    assert body["quota_llm_tokens"] == 2_000_000
    assert body["quota_storage_bytes"] == 5 * GIB
    usage = body["usage"]
    assert usage["transcription_minutes"]["limit"] == 1200
    assert usage["transcription_minutes"]["default_limit"] == 600
    assert usage["llm_tokens"]["limit"] == 2_000_000
    assert usage["llm_tokens"]["default_limit"] == 5_000_000
    assert usage["storage_bytes"]["limit"] == 5 * GIB
    assert usage["storage_bytes"]["default_limit"] == 100 * GIB

    stored = ctx.institution(ALPHA)
    assert stored.quota_transcription_minutes == 1200
    assert stored.quota_storage_bytes == 5 * GIB
    [event] = ctx.audit_events(ALPHA)
    assert event.user_id == ALPHA_ADMIN
    assert event.details["changes"] == {
        "quota_transcription_minutes": {"from": None, "to": 1200},
        "quota_llm_tokens": {"from": None, "to": 2_000_000},
        "quota_storage_bytes": {"from": None, "to": 5 * GIB},
    }


def test_null_quota_resets_to_global_default(ctx: InstitutionFixture) -> None:
    ctx.client.patch(
        "/api/v1/institution",
        json={"quota_llm_tokens": 1000, "quota_storage_bytes": GIB},
    )

    response = ctx.client.patch("/api/v1/institution", json={"quota_llm_tokens": None})

    assert response.status_code == 200
    body = response.json()
    assert body["quota_llm_tokens"] is None
    assert body["usage"]["llm_tokens"]["limit"] == 5_000_000
    # Campo omitido não é alterado.
    assert body["quota_storage_bytes"] == GIB
    assert ctx.audit_events(ALPHA)[-1].details["changes"] == {
        "quota_llm_tokens": {"from": 1000, "to": None}
    }
    # Voltar ao padrão quando já está no padrão não gera auditoria.
    ctx.client.patch("/api/v1/institution", json={"quota_llm_tokens": None})
    assert len(ctx.audit_events(ALPHA)) == 2


def test_employee_cannot_change_quotas(ctx: InstitutionFixture) -> None:
    ctx.act_as(ALPHA_EMPLOYEE)

    response = ctx.client.patch("/api/v1/institution", json={"quota_llm_tokens": 10})

    assert response.status_code == 403
    assert ctx.institution(ALPHA).quota_llm_tokens is None
    assert ctx.audit_events(ALPHA) == []


@pytest.mark.parametrize(
    "payload",
    [
        {"quota_transcription_minutes": 0},
        {"quota_transcription_minutes": -5},
        {"quota_transcription_minutes": 1_000_001},
        {"quota_transcription_minutes": 12.5},
        {"quota_transcription_minutes": "600"},
        {"quota_llm_tokens": 0},
        {"quota_llm_tokens": 10_000_000_001},
        {"quota_llm_tokens": True},
        {"quota_storage_bytes": 0},
        {"quota_storage_bytes": 100 * 1024**4 + 1},
        {"quota_storage_gb": 10},
    ],
)
def test_rejects_invalid_quotas(ctx: InstitutionFixture, payload: dict[str, object]) -> None:
    response = ctx.client.patch("/api/v1/institution", json=payload)

    assert response.status_code == 422
    stored = ctx.institution(ALPHA)
    assert stored.quota_transcription_minutes is None
    assert stored.quota_llm_tokens is None
    assert stored.quota_storage_bytes is None
    assert ctx.audit_events(ALPHA) == []


def test_quotas_are_isolated_between_institutions(ctx: InstitutionFixture) -> None:
    ctx.act_as(BETA_ADMIN)

    response = ctx.client.patch("/api/v1/institution", json={"quota_llm_tokens": 42})

    assert response.status_code == 200
    assert response.json()["id"] == BETA
    assert ctx.institution(BETA).quota_llm_tokens == 42
    assert ctx.institution(ALPHA).quota_llm_tokens is None
    ctx.act_as(ALPHA_ADMIN)
    alpha = ctx.client.get("/api/v1/institution").json()
    assert alpha["quota_llm_tokens"] is None
    assert alpha["usage"]["llm_tokens"]["limit"] == 5_000_000
    assert ctx.audit_events(ALPHA) == []
