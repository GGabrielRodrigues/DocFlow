"""BE-21: solicitações de titulares (RF-31) e política de retenção da instituição (RN-14)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.core.config import Settings
from docflow.domain.lgpd import ANONYMIZED_USER_NAME
from docflow.infra.auth.hasher import PasswordHasher
from docflow.infra.database.models import (
    AuditLogModel,
    DocumentModel,
    DocumentVersionModel,
    InstitutionModel,
    MediaModel,
    MediaShareModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.main import create_app

ALPHA = "11111111-1111-4111-8111-111111111111"
BETA = "22222222-2222-4222-8222-222222222222"
ALPHA_ADMIN = "aaaaaaaa-0000-4000-8000-000000000001"
ALPHA_EMPLOYEE = "aaaaaaaa-0000-4000-8000-000000000002"
ALPHA_OTHER_ADMIN = "aaaaaaaa-0000-4000-8000-000000000003"
BETA_ADMIN = "bbbbbbbb-0000-4000-8000-000000000001"
URL = "/api/v1/lgpd/data-subject-requests"


@dataclass
class Ctx:
    client: TestClient
    factory: sessionmaker[Session]
    act_as: Callable[[str], None]
    document_id: str
    media_id: str

    def user(self, user_id: str) -> UserModel:
        with self.factory() as db:
            user = db.get(UserModel, user_id)
            assert user is not None
            return user

    def events(self, action: str) -> list[AuditLogModel]:
        with self.factory() as db:
            return list(db.scalars(select(AuditLogModel).where(AuditLogModel.action == action)))


def _user(user_id: str, institution_id: str, name: str, email: str, role: str) -> UserModel:
    return UserModel(
        id=user_id,
        institution_id=institution_id,
        name=name,
        email=email,
        password_hash=PasswordHasher().hash("senha-secreta"),
        role=role,
        status="ACTIVE",
    )


@pytest.fixture
def ctx(tmp_path: Path) -> Ctx:
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'lgpd.db').as_posix()}")
    app = create_app(settings)
    factory = create_session_factory(settings)
    users = {
        ALPHA_ADMIN: _user(ALPHA_ADMIN, ALPHA, "Ana Admin", "ana@alfa.org", "ADMIN"),
        ALPHA_EMPLOYEE: _user(
            ALPHA_EMPLOYEE, ALPHA, "Bruno Funcionário", "bruno@alfa.org", "EMPLOYEE"
        ),
        ALPHA_OTHER_ADMIN: _user(ALPHA_OTHER_ADMIN, ALPHA, "Carla", "carla@alfa.org", "ADMIN"),
        BETA_ADMIN: _user(BETA_ADMIN, BETA, "Bia Admin", "bia@beta.org", "ADMIN"),
    }
    document_id = str(uuid4())
    media_id = str(uuid4())
    with factory() as db:
        db.add_all(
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
            ]
        )
        db.flush()
        db.add_all(list(users.values()))
        db.flush()
        db.add(
            MediaModel(
                id=media_id,
                institution_id=ALPHA,
                author_id=ALPHA_EMPLOYEE,
                original_filename="reuniao.mp4",
                content_type="video/mp4",
                size_bytes=10,
                declared_duration_seconds=60,
                storage_bucket="media-raw",
                storage_key=f"{ALPHA}/{media_id}/reuniao.mp4",
                multipart_upload_id="upload",
                status="READY",
            )
        )
        db.add(
            DocumentModel(
                id=document_id,
                institution_id=ALPHA,
                author_id=ALPHA_EMPLOYEE,
                title="Ata aprovada",
                status="APPROVED",
                current_version_number=1,
            )
        )
        db.flush()
        db.add(MediaShareModel(media_id=media_id, user_id=ALPHA_EMPLOYEE))
        db.add(
            DocumentVersionModel(
                institution_id=ALPHA,
                document_id=document_id,
                editor_id=ALPHA_EMPLOYEE,
                version_number=1,
                title="Ata aprovada",
                sections={"pauta": "texto"},
                extracted_fields={},
                status="APPROVED",
                change_type="CREATED",
            )
        )
        db.add(
            AuditLogModel(
                institution_id=ALPHA,
                user_id=ALPHA_EMPLOYEE,
                action="auth.login_succeeded",
                resource_type="auth",
                details={},
                ip_address="10.0.0.1",
            )
        )
        db.commit()
        for user in users.values():
            db.expunge(user)

    current = {"user": users[ALPHA_ADMIN]}
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    def act_as(user_id: str) -> None:
        current["user"] = users[user_id]

    return Ctx(TestClient(app), factory, act_as, document_id, media_id)


def test_admin_exports_subject_data(ctx: Ctx) -> None:
    response = ctx.client.post(
        URL, json={"request_type": "EXPORT", "subject_user_id": ALPHA_EMPLOYEE}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["request_type"] == "EXPORT"
    assert body["erasure"] is None
    export = body["export"]
    assert export["user"]["email"] == "bruno@alfa.org"
    assert "password_hash" not in export["user"]
    assert [item["id"] for item in export["media"]] == [ctx.media_id]
    assert export["shared_media_ids"] == [ctx.media_id]
    assert [item["id"] for item in export["documents"]] == [ctx.document_id]
    assert export["document_versions"][0]["document_id"] == ctx.document_id
    assert [event["ip_address"] for event in export["audit_events"]] == ["10.0.0.1"]
    [event] = ctx.events("lgpd.data_subject_exported")
    assert event.user_id == ALPHA_ADMIN
    assert event.resource_type == "user"
    assert event.resource_id == ALPHA_EMPLOYEE
    assert event.details == {"request_type": "EXPORT"}


def test_admin_deletes_subject_by_anonymizing_and_preserving_authorship(ctx: Ctx) -> None:
    response = ctx.client.post(
        URL, json={"request_type": "DELETE", "subject_user_id": ALPHA_EMPLOYEE}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["export"] is None
    assert body["erasure"]["already_anonymized"] is False
    assert body["erasure"]["media_shares_removed"] == 1
    assert body["erasure"]["retained"]
    user = ctx.user(ALPHA_EMPLOYEE)
    assert user.name == ANONYMIZED_USER_NAME
    assert "bruno" not in user.email
    assert user.email.endswith("@anonimizado.invalid")
    assert user.status == "INACTIVE"
    assert user.anonymized_at is not None
    assert not PasswordHasher().verify("senha-secreta", user.password_hash)
    with ctx.factory() as db:
        document = db.get(DocumentModel, ctx.document_id)
        assert document is not None and document.status == "APPROVED"
        assert document.author_id == ALPHA_EMPLOYEE
        version = db.scalar(
            select(DocumentVersionModel).where(DocumentVersionModel.document_id == ctx.document_id)
        )
        assert version is not None and version.editor_id == ALPHA_EMPLOYEE
        assert db.scalars(select(MediaShareModel)).all() == []
        # A trilha de auditoria anterior continua intacta.
        assert db.scalar(
            select(AuditLogModel).where(AuditLogModel.action == "auth.login_succeeded")
        )
    [event] = ctx.events("lgpd.data_subject_deleted")
    assert event.resource_id == ALPHA_EMPLOYEE
    assert event.details == {
        "request_type": "DELETE",
        "already_anonymized": False,
        "media_shares_removed": 1,
    }
    assert "bruno" not in str(event.details).lower()


def test_delete_is_idempotent(ctx: Ctx) -> None:
    payload = {"request_type": "DELETE", "subject_user_id": ALPHA_EMPLOYEE}
    first = ctx.client.post(URL, json=payload).json()["erasure"]
    second = ctx.client.post(URL, json=payload).json()["erasure"]

    assert second["already_anonymized"] is True
    assert second["anonymized_at"] == first["anonymized_at"]
    assert len(ctx.events("lgpd.data_subject_deleted")) == 2


def test_admin_cannot_delete_own_data(ctx: Ctx) -> None:
    response = ctx.client.post(URL, json={"request_type": "DELETE", "subject_user_id": ALPHA_ADMIN})

    assert response.status_code == 409
    assert ctx.user(ALPHA_ADMIN).name == "Ana Admin"


def test_last_active_admin_cannot_be_deleted(ctx: Ctx) -> None:
    ctx.act_as(ALPHA_OTHER_ADMIN)
    with ctx.factory() as db:
        admin = db.get(UserModel, ALPHA_OTHER_ADMIN)
        assert admin is not None
        admin.role = "EMPLOYEE"
        db.commit()

    response = ctx.client.post(URL, json={"request_type": "DELETE", "subject_user_id": ALPHA_ADMIN})

    assert response.status_code == 409
    assert "RN-02" in response.json()["detail"]


def test_other_admin_can_be_deleted_when_another_admin_remains(ctx: Ctx) -> None:
    response = ctx.client.post(
        URL, json={"request_type": "DELETE", "subject_user_id": ALPHA_OTHER_ADMIN}
    )

    assert response.status_code == 200
    assert ctx.user(ALPHA_OTHER_ADMIN).status == "INACTIVE"


def test_employee_cannot_handle_requests(ctx: Ctx) -> None:
    ctx.act_as(ALPHA_EMPLOYEE)

    response = ctx.client.post(
        URL, json={"request_type": "EXPORT", "subject_user_id": ALPHA_EMPLOYEE}
    )

    assert response.status_code == 403
    assert ctx.events("lgpd.data_subject_exported") == []


@pytest.mark.parametrize("request_type", ["EXPORT", "DELETE"])
def test_subject_from_other_institution_is_not_found(ctx: Ctx, request_type: str) -> None:
    response = ctx.client.post(
        URL, json={"request_type": request_type, "subject_user_id": BETA_ADMIN}
    )

    assert response.status_code == 404
    assert ctx.user(BETA_ADMIN).name == "Bia Admin"


def test_rejects_unknown_request_type(ctx: Ctx) -> None:
    response = ctx.client.post(
        URL, json={"request_type": "RECTIFY", "subject_user_id": ALPHA_EMPLOYEE}
    )

    assert response.status_code == 422


# --- Política de retenção em /api/v1/institution ------------------------------------------


def test_institution_exposes_default_retention(ctx: Ctx) -> None:
    assert ctx.client.get("/api/v1/institution").json()["retention_days"] == 90


def test_admin_updates_retention_and_audits_diff(ctx: Ctx) -> None:
    response = ctx.client.patch("/api/v1/institution", json={"retention_days": 30})

    assert response.status_code == 200
    assert response.json()["retention_days"] == 30
    [event] = ctx.events("institution_update")
    assert event.details == {"changes": {"retention_days": {"from": 90, "to": 30}}}


@pytest.mark.parametrize("value", [0, 6, 3651, None, "30", 30.5, True])
def test_rejects_invalid_retention(ctx: Ctx, value: object) -> None:
    response = ctx.client.patch("/api/v1/institution", json={"retention_days": value})

    assert response.status_code == 422
    with ctx.factory() as db:
        institution = db.get(InstitutionModel, ALPHA)
        assert institution is not None and institution.retention_days == 90


def test_employee_cannot_change_retention(ctx: Ctx) -> None:
    ctx.act_as(ALPHA_EMPLOYEE)

    assert ctx.client.patch("/api/v1/institution", json={"retention_days": 30}).status_code == 403


def test_migration_adds_and_removes_retention_columns(tmp_path: Path) -> None:
    database_url = f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    engine = create_engine(database_url)
    try:
        command.upgrade(config, "0018_retention_lgpd")
        columns = {column["name"] for column in inspect(engine).get_columns("institutions")}
        assert "retention_days" in columns
        assert "anonymized_at" in {c["name"] for c in inspect(engine).get_columns("users")}
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO institutions (id, name, institution_type, cnpj, email, "
                "ai_processing_enabled, allow_author_self_approval, created_at) "
                "VALUES ('i1', 'Inst', 'SCHOOL', '11222333000181', 'a@b.org', 0, 0, "
                "'2026-01-01 00:00:00')"
            )
            stored = connection.exec_driver_sql(
                "SELECT retention_days FROM institutions WHERE id = 'i1'"
            ).scalar()
        assert stored == 90

        command.downgrade(config, "-1")
        inspector = inspect(engine)
        assert "retention_days" not in {c["name"] for c in inspector.get_columns("institutions")}
        assert "anonymized_at" not in {c["name"] for c in inspector.get_columns("users")}
    finally:
        engine.dispose()
