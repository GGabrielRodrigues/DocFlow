from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.api.routers.documents import RegeneratedSection
from docflow.core.config import Settings
from docflow.domain.documents import DocumentStatus
from docflow.infra.database.models import (
    AuditLogModel,
    DocumentModel,
    DocumentVersionImmutableError,
    DocumentVersionModel,
    InstitutionModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.llm import FakeLLMProvider
from docflow.main import create_app


def _client(
    tmp_path: Path,
    *,
    role: str = "ADMIN",
    provider: FakeLLMProvider | None = None,
) -> tuple[TestClient, UserModel, sessionmaker[Session], str, FakeLLMProvider]:
    institution_id = str(uuid4())
    user = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Usuário",
        email="user@example.com",
        password_hash="test",
        role=role,
        status="ACTIVE",
    )
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'documents.db').resolve().as_posix()}")
    llm_provider = provider or FakeLLMProvider()
    app = create_app(settings, llm_provider=llm_provider)
    factory = create_session_factory(settings)
    app.dependency_overrides[get_current_user] = lambda: user
    with factory() as db:
        db.add(
            InstitutionModel(
                id=institution_id,
                name="Instituição",
                institution_type="SCHOOL",
                cnpj="11222333000181",
                email="institution@example.com",
            )
        )
        db.add(user)
        db.commit()
    return TestClient(app), user, factory, institution_id, llm_provider


def _create_document(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/documents",
        json={
            "title": "Ata da reunião",
            "sections": {"pauta": "A pauta inicial", "deliberacoes": "Sem deliberações"},
            "extracted_fields": {"participantes": {"value": ["Joana"]}},
        },
    )
    assert response.status_code == 201
    return response.json()


def test_document_edit_history_diff_restore_and_immutable_versions(tmp_path: Path) -> None:
    client, _, factory, _, _ = _client(tmp_path)
    created = _create_document(client)
    document_id = created["id"]
    assert created["status"] == "DRAFT"
    assert created["current_version_number"] == 1

    edited = client.patch(
        f"/api/v1/documents/{document_id}",
        json={
            "expected_version_number": 1,
            "title": "Ata revisada",
            "sections": {"pauta": "Nova pauta", "deliberacoes": "Uma decisão"},
            "change_note": "Correção editorial",
        },
    )
    assert edited.status_code == 200
    assert edited.json()["current_version_number"] == 2
    assert edited.json()["status"] == "DRAFT"

    versions = client.get(f"/api/v1/documents/{document_id}/versions").json()
    assert [item["version_number"] for item in versions["items"]] == [2, 1]
    comparison = client.get(
        f"/api/v1/documents/{document_id}/diff?from_version=1&to_version=2"
    )
    assert comparison.status_code == 200
    assert comparison.json()["changed_sections"]["pauta"]["before"] == "A pauta inicial"
    assert comparison.json()["changed_sections"]["deliberacoes"]["after"] == "Uma decisão"
    assert comparison.json()["title_diff"]["after"] == "Ata revisada"
    assert "@@ -" in comparison.json()["changed_sections"]["pauta"]["unified_diff"]

    restored = client.post(
        f"/api/v1/documents/{document_id}/restore",
        json={"source_version_number": 1, "expected_version_number": 2},
    )
    assert restored.status_code == 200
    assert restored.json()["current_version_number"] == 3
    assert restored.json()["status"] == "DRAFT"
    assert restored.json()["current_version"]["restored_from_version_number"] == 1
    assert restored.json()["current_version"]["sections"]["pauta"] == "A pauta inicial"

    with factory() as db:
        original = db.scalar(
            select(DocumentVersionModel).where(
                DocumentVersionModel.document_id == document_id,
                DocumentVersionModel.version_number == 1,
            )
        )
        assert original is not None
        original.sections = {"pauta": "mutação"}
        with pytest.raises(DocumentVersionImmutableError):
            db.commit()
        db.rollback()

    stale = client.patch(
        f"/api/v1/documents/{document_id}",
        json={"expected_version_number": 1, "title": "Stale edit"},
    )
    assert stale.status_code == 409


def test_editing_an_approved_document_creates_a_new_draft_snapshot(tmp_path: Path) -> None:
    client, user, factory, institution_id, _ = _client(tmp_path)
    document_id = str(uuid4())
    with factory() as db:
        db.add(
            DocumentModel(
                id=document_id,
                institution_id=institution_id,
                author_id=user.id,
                title="Aprovado",
                status=DocumentStatus.APPROVED.value,
                current_version_number=1,
            )
        )
        db.add(
            DocumentVersionModel(
                id=str(uuid4()),
                institution_id=institution_id,
                document_id=document_id,
                editor_id=user.id,
                version_number=1,
                title="Aprovado",
                sections={"pauta": "Conteúdo aprovado"},
                extracted_fields={},
                status=DocumentStatus.APPROVED.value,
                change_type="CREATED",
            )
        )
        db.commit()

    response = client.patch(
        f"/api/v1/documents/{document_id}",
        json={"expected_version_number": 1, "sections": {"pauta": "Conteúdo alterado"}},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "DRAFT"
    assert response.json()["current_version_number"] == 2

    with factory() as db:
        versions = list(
            db.scalars(
                select(DocumentVersionModel)
                .where(DocumentVersionModel.document_id == document_id)
                .order_by(DocumentVersionModel.version_number)
            ).all()
        )
        assert [version.status for version in versions] == ["APPROVED", "DRAFT"]
        assert versions[0].sections == {"pauta": "Conteúdo aprovado"}


def test_document_in_validation_is_locked_and_other_authors_cannot_read(
    tmp_path: Path,
) -> None:
    client, user, factory, institution_id, _ = _client(tmp_path)
    document_id = str(uuid4())
    with factory() as db:
        db.add(
            DocumentModel(
                id=document_id,
                institution_id=institution_id,
                author_id=user.id,
                title="Em validação",
                status=DocumentStatus.IN_VALIDATION.value,
                current_version_number=1,
            )
        )
        db.add(
            DocumentVersionModel(
                id=str(uuid4()),
                institution_id=institution_id,
                document_id=document_id,
                editor_id=user.id,
                version_number=1,
                title="Em validação",
                sections={"pauta": "Pauta"},
                extracted_fields={},
                status=DocumentStatus.IN_VALIDATION.value,
                change_type="CREATED",
            )
        )
        other_user = UserModel(
            id=str(uuid4()),
            institution_id=institution_id,
            name="Outra pessoa",
            email="other@example.com",
            password_hash="test",
            role="EMPLOYEE",
            status="ACTIVE",
        )
        db.add(other_user)
        db.commit()

    update = client.patch(
        f"/api/v1/documents/{document_id}",
        json={"expected_version_number": 1, "sections": {"pauta": "Alterada"}},
    )
    assert update.status_code == 409

    client.app.dependency_overrides[get_current_user] = lambda: other_user
    assert client.get(f"/api/v1/documents/{document_id}").status_code == 404
    assert client.get("/api/v1/documents").json()["total"] == 0


def test_section_regeneration_requires_consent_and_creates_a_new_version(
    tmp_path: Path,
) -> None:
    provider = FakeLLMProvider(input_tokens=11, output_tokens=4)
    client, _, factory, _, _ = _client(tmp_path, provider=provider)
    created = _create_document(client)
    document_id = created["id"]
    payload = {
        "expected_version_number": 1,
        "instruction": "Use a linguagem formal",
        "source_material": "A pauta foi aprovada por unanimidade.",
    }

    denied = client.post(
        f"/api/v1/documents/{document_id}/sections/pauta/regenerate",
        json=payload,
    )
    assert denied.status_code == 403
    assert not provider.calls

    consent = client.patch(
        "/api/v1/institutions/ai-processing-consent",
        json={"enabled": True},
    )
    assert consent.status_code == 200
    assert consent.json()["enabled"] is True
    provider.responses.append(
        RegeneratedSection(content="A pauta foi aprovada por unanimidade.")
    )

    response = client.post(
        f"/api/v1/documents/{document_id}/sections/pauta/regenerate",
        json=payload,
    )
    assert response.status_code == 200
    assert response.json()["current_version_number"] == 2
    assert response.json()["status"] == "DRAFT"
    assert (
        response.json()["current_version"]["sections"]["pauta"]
        == "A pauta foi aprovada por unanimidade."
    )
    assert response.json()["current_version"]["change_type"] == "SECTION_REGENERATED"
    assert response.json()["current_version"]["llm_input_tokens"] == 11
    assert response.json()["current_version"]["llm_output_tokens"] == 4
    assert provider.calls[0][2].__name__ == "RegeneratedSection"
    assert "A pauta foi aprovada" in provider.calls[0][1]

    with factory() as db:
        audit = db.scalar(
            select(AuditLogModel).where(
                AuditLogModel.action == "document.section_regenerated",
                AuditLogModel.resource_id == document_id,
            )
        )
        assert audit is not None
        assert "source_material" not in audit.details
        assert audit.details["input_tokens"] == 11


def test_only_administrators_can_change_ai_consent(tmp_path: Path) -> None:
    client, _, _, _, _ = _client(tmp_path, role="EMPLOYEE")

    response = client.patch(
        "/api/v1/institutions/ai-processing-consent",
        json={"enabled": True},
    )

    assert response.status_code == 403

