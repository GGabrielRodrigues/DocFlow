import base64
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.core.config import Settings
from docflow.infra.database.models import (
    AuditLogModel,
    InstitutionModel,
    TemplateModel,
    TemplateVersionModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.main import create_app


def _client(
    tmp_path: Path,
) -> tuple[TestClient, UserModel, sessionmaker[Session], str]:
    institution_id = str(uuid4())
    user_id = str(uuid4())
    database_path = (tmp_path / "templates.db").resolve().as_posix()
    settings = Settings(database_url=f"sqlite:///{database_path}")
    app: FastAPI = create_app(settings)
    factory = create_session_factory(settings)
    user = UserModel(
        id=user_id,
        institution_id=institution_id,
        name="Admin",
        email="admin@example.com",
        password_hash="test",
        role="ADMIN",
        status="ACTIVE",
    )
    app.dependency_overrides[get_current_user] = lambda: user
    with factory() as db:
        db.add(
            InstitutionModel(
                id=institution_id,
                name="Instituição",
                institution_type="SCHOOL",
                cnpj="11222333000181",
                email="instituicao@example.com",
            )
        )
        db.add(user)
        db.commit()
    return TestClient(app), user, factory, institution_id


def _html_payload(name: str = "Ata customizada", version_text: str = "primeira") -> dict:
    return {
        "name": name,
        "category": "ATA",
        "description": "Modelo institucional",
        "fields_schema": [
            {
                "key": "data",
                "label": "Data",
                "type": "date",
                "required": True,
                "validation": {"min_date": "2024-01-01"},
            },
            {
                "key": "participantes",
                "label": "Participantes",
                "type": "list",
                "required": False,
                "validation": {"min_items": 0, "max_items": 10},
            },
        ],
        "body_format": "HTML",
        "body_content": f"<h1>{{{{ data }}}}</h1><p>{version_text}</p>",
    }


def test_create_publish_and_deactivate_template_preserves_immutable_versions(
    tmp_path: Path,
) -> None:
    client, user, factory, _ = _client(tmp_path)
    created = client.post("/api/v1/templates", json=_html_payload())
    assert created.status_code == 201
    template = created.json()
    assert template["current_version_number"] == 1
    template_id = template["id"]

    next_payload = _html_payload()
    next_payload.pop("name")
    next_payload.pop("category")
    next_payload.pop("description")
    next_payload["body_content"] = "<h1>Nova versão</h1>"
    published = client.post(
        f"/api/v1/templates/{template_id}/versions",
        json=next_payload,
    )
    assert published.status_code == 201
    assert published.json()["version_number"] == 2

    versions = client.get(f"/api/v1/templates/{template_id}/versions").json()
    assert versions["total"] == 2
    assert [version["version_number"] for version in versions["items"]] == [2, 1]
    assert "body_content" not in versions["items"][0]
    first_page = client.get(f"/api/v1/templates/{template_id}/versions?page=1&page_size=1").json()
    assert first_page["total_pages"] == 2
    assert len(first_page["items"]) == 1

    renamed = client.patch(
        f"/api/v1/templates/{template_id}",
        json={"name": "Ata atualizada"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Ata atualizada"
    assert renamed.json()["current_version_number"] == 2

    deactivated = client.delete(f"/api/v1/templates/{template_id}")
    assert deactivated.status_code == 204
    assert client.get("/api/v1/templates").json()["total"] == 4
    assert client.get(f"/api/v1/templates/{template_id}").status_code == 200

    employee = UserModel(
        id=str(uuid4()),
        institution_id=user.institution_id,
        name="Funcionária",
        email="employee@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    with factory() as db:
        db.add(employee)
        db.commit()
    client.app.dependency_overrides[get_current_user] = lambda: employee
    assert client.get(f"/api/v1/templates/{template_id}").status_code == 404

    with factory() as db:
        stored_versions = list(
            db.scalars(
                select(TemplateVersionModel).where(TemplateVersionModel.template_id == template_id)
            ).all()
        )
        assert [version.version_number for version in stored_versions] == [1, 2]
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLogModel)
                .where(
                    AuditLogModel.institution_id == user.institution_id,
                    AuditLogModel.resource_type == "template",
                )
            )
            == 4
        )


def test_system_seed_is_idempotent_and_employee_cannot_mutate_it(tmp_path: Path) -> None:
    client, user, factory, _ = _client(tmp_path)
    templates = client.get("/api/v1/templates").json()
    assert templates["total"] == 4
    assert all(item["is_system_default"] for item in templates["items"])

    system_template_id = templates["items"][0]["id"]
    assert (
        client.patch(
            f"/api/v1/templates/{system_template_id}",
            json={"name": "Nome alterado"},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/templates/{system_template_id}").status_code == 403
    version_payload = _html_payload()
    version_payload.pop("name")
    version_payload.pop("category")
    version_payload.pop("description")
    assert (
        client.post(
            f"/api/v1/templates/{system_template_id}/versions",
            json=version_payload,
        ).status_code
        == 403
    )

    app = client.app
    employee = UserModel(
        id=str(uuid4()),
        institution_id=user.institution_id,
        name="Funcionária",
        email="employee@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    with factory() as db:
        db.add(employee)
        db.commit()
    app.dependency_overrides[get_current_user] = lambda: employee

    defaults = client.get("/api/v1/templates").json()
    assert defaults["total"] == 4
    assert client.post("/api/v1/templates", json=_html_payload()).status_code == 403
    assert client.delete(f"/api/v1/templates/{templates['items'][0]['id']}").status_code == 403

    with factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(TemplateModel)
                .where(TemplateModel.is_system_default.is_(True))
            )
            == 4
        )


def test_templates_are_isolated_by_institution(tmp_path: Path) -> None:
    client, user, factory, _ = _client(tmp_path)
    created = client.post("/api/v1/templates", json=_html_payload())
    assert created.status_code == 201

    other_institution_id = str(uuid4())
    other_user = UserModel(
        id=str(uuid4()),
        institution_id=other_institution_id,
        name="Outro admin",
        email="other@example.com",
        password_hash="test",
        role="ADMIN",
        status="ACTIVE",
    )
    with factory() as db:
        db.add(
            InstitutionModel(
                id=other_institution_id,
                name="Outra instituição",
                institution_type="SCHOOL",
                cnpj="33444555000181",
                email="outra@example.com",
            )
        )
        db.add(other_user)
        db.commit()
    client.app.dependency_overrides[get_current_user] = lambda: other_user

    template_id = created.json()["id"]
    assert client.get(f"/api/v1/templates/{template_id}").status_code == 404


def test_docx_body_is_validated_and_round_trips(tmp_path: Path) -> None:
    client, _, _, _ = _client(tmp_path)
    archive = BytesIO()
    with ZipFile(archive, "w", ZIP_DEFLATED) as docx:
        docx.writestr("[Content_Types].xml", "<Types/>")
        docx.writestr("word/document.xml", "<document/>")
    payload = _html_payload()
    payload.pop("body_content")
    payload["body_format"] = "DOCX"
    payload["docx_base64"] = base64.b64encode(archive.getvalue()).decode("ascii")

    created = client.post("/api/v1/templates", json=payload)
    assert created.status_code == 201
    version = created.json()["current_version"]
    assert version["body_format"] == "DOCX"
    assert version["docx_base64"] == payload["docx_base64"]

    invalid = dict(payload)
    invalid["docx_base64"] = base64.b64encode(b"not a zip").decode("ascii")
    assert client.post("/api/v1/templates", json=invalid).status_code == 422


def test_html_template_rejects_undeclared_fields_and_list_is_paginated(
    tmp_path: Path,
) -> None:
    client, _, _, _ = _client(tmp_path)
    invalid = _html_payload()
    invalid["body_content"] = "<p>{{ campo_ausente }}</p>"
    response = client.post("/api/v1/templates", json=invalid)
    assert response.status_code == 422
    assert "campos não definidos" in response.text

    listing = client.get("/api/v1/templates?page=2&page_size=2").json()
    assert listing["page"] == 2
    assert listing["page_size"] == 2
    assert listing["total"] == 4
    assert listing["total_pages"] == 2
    assert len(listing["items"]) == 2


def test_sqlite_rejects_direct_modification_of_published_versions(tmp_path: Path) -> None:
    client, _, factory, _ = _client(tmp_path)
    created = client.post("/api/v1/templates", json=_html_payload())
    assert created.status_code == 201
    version_id = created.json()["current_version"]["id"]

    engine = factory.kw["bind"]
    with engine.connect() as connection, pytest.raises(IntegrityError, match="immutable"):
        connection.execute(
            text("UPDATE template_versions SET version_number = 99 WHERE id = :id"),
            {"id": version_id},
        )
        connection.commit()
