from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.api.routers.documents import (
    DocumentReviewFinding,
    DocumentReviewOutput,
    RegeneratedSection,
    get_document_email_service,
)
from docflow.application.email_service import EmailNotificationService
from docflow.core.config import Settings
from docflow.domain.documents import DocumentStatus
from docflow.domain.ports.email import EmailConnectionError, EmailDeliveryError
from docflow.infra.database.models import (
    AuditLogModel,
    DocumentModel,
    DocumentVersionImmutableError,
    DocumentVersionModel,
    InstitutionModel,
    TemplateModel,
    TemplateVersionModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.email.memory import FakeEmailSender
from docflow.infra.llm import FakeLLMProvider
from docflow.infra.storage import InMemoryObjectStorage
from docflow.main import create_app
from docflow.tasks import jobs as jobs_task


def _client(
    tmp_path: Path,
    *,
    role: str = "ADMIN",
    provider: FakeLLMProvider | None = None,
    storage: InMemoryObjectStorage | None = None,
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
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'documents.db').resolve().as_posix()}",
        celery_task_always_eager=storage is not None,
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        storage_endpoint="http://storage.example.test" if storage is not None else None,
        storage_access_key="test-key" if storage is not None else None,
        storage_secret_key="test-secret" if storage is not None else None,
    )
    llm_provider = provider or FakeLLMProvider()
    app = create_app(settings, storage=storage, llm_provider=llm_provider)
    email_sender = FakeEmailSender()
    app.dependency_overrides[get_document_email_service] = lambda: EmailNotificationService(
        email_sender
    )
    app.state.test_email_sender = email_sender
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


@pytest.mark.parametrize(
    ("export_format", "content_type", "rendered_content"),
    [
        (
            "DOCX",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            b"docx-content",
        ),
        ("PDF", "application/pdf", b"%PDF-1.7"),
    ],
)
def test_document_export_job_stores_file_and_returns_signed_url(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    export_format: str,
    content_type: str,
    rendered_content: bytes,
) -> None:
    storage = InMemoryObjectStorage()
    client, _, factory, _, _ = _client(tmp_path, storage=storage)
    monkeypatch.setattr(
        jobs_task,
        "render_document_export",
        lambda **kwargs: rendered_content,
    )
    monkeypatch.setattr(jobs_task, "S3ObjectStorage", lambda **kwargs: storage)
    monkeypatch.setattr(jobs_task, "_notify_job_result", lambda *args, **kwargs: None)
    document = _create_document(client)

    requested = client.post(
        f"/api/v1/documents/{document['id']}/exports",
        headers={"Idempotency-Key": "document-export-1"},
        json={"expected_version_number": 1, "format": export_format},
    )
    assert requested.status_code == 202
    job_id = requested.json()["job_id"]

    status_response = client.get(
        f"/api/v1/documents/{document['id']}/exports/{job_id}"
    )
    assert status_response.status_code == 200
    assert status_response.json()["state"] == "COMPLETED"
    assert status_response.json()["download_url"].startswith("memory://documents/")
    assert status_response.json()["expires_in"] == 900

    repeated = client.post(
        f"/api/v1/documents/{document['id']}/exports",
        headers={"Idempotency-Key": "document-export-1"},
        json={"expected_version_number": 1, "format": export_format},
    )
    assert repeated.status_code == 202
    assert repeated.json()["job_id"] == job_id
    assert len(storage.objects) == 1
    stored_object = next(iter(storage.objects.values()))
    assert stored_object["body"] == rendered_content
    assert stored_object["content_type"] == content_type

    with factory() as db:
        audit_actions = set(
            db.scalars(
                select(AuditLogModel.action).where(
                    AuditLogModel.resource_id == document["id"]
                )
            )
        )
    assert "document.export_requested" in audit_actions
    assert "document.exported" in audit_actions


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
    comparison = client.get(f"/api/v1/documents/{document_id}/diff?from_version=1&to_version=2")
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


def test_document_in_validation_is_locked_and_available_to_reviewers(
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
    assert client.get(f"/api/v1/documents/{document_id}").status_code == 200
    assert client.get("/api/v1/documents/pending-validation").json()["total"] == 1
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
    provider.responses.append(RegeneratedSection(content="A pauta foi aprovada por unanimidade."))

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


def test_document_review_returns_actionable_suggestions_without_editing_document(
    tmp_path: Path,
) -> None:
    provider = FakeLLMProvider(input_tokens=17, output_tokens=9)
    client, user, factory, institution_id, _ = _client(tmp_path, provider=provider)
    document = _create_document(client)
    template_id = str(uuid4())
    template_version_id = str(uuid4())
    with factory() as db:
        db.add(
            TemplateModel(
                id=template_id,
                institution_id=institution_id,
                created_by_id=user.id,
                name="Modelo de ata",
                category="ATA",
                description=None,
                is_system_default=False,
                is_active=True,
                current_version_number=1,
            )
        )
        db.add(
            TemplateVersionModel(
                id=template_version_id,
                template_id=template_id,
                institution_id=institution_id,
                published_by_id=user.id,
                version_number=1,
                fields_schema=[
                    {
                        "key": "pauta",
                        "label": "Pauta",
                        "type": "text",
                        "required": True,
                        "validation": {},
                    }
                ],
                body_format="HTML",
                body_content=b"<h1>{{ pauta }}</h1>",
            )
        )
        stored_document = db.get(DocumentModel, document["id"])
        assert stored_document is not None
        stored_document.template_version_id = template_version_id
        db.commit()

    denied = client.post(
        f"/api/v1/documents/{document['id']}/review",
        json={"expected_version_number": 1},
    )
    assert denied.status_code == 403
    assert not provider.calls

    consent = client.patch(
        "/api/v1/institutions/ai-processing-consent",
        json={"enabled": True},
    )
    assert consent.status_code == 200
    provider.responses.append(
        DocumentReviewOutput(
            summary="Foi encontrada uma divergência com o modelo.",
            findings=[
                DocumentReviewFinding(
                    category="TEMPLATE_DIVERGENCE",
                    severity="MEDIUM",
                    location="pauta",
                    issue="A seção não apresenta uma pauta identificável.",
                    suggestion="Descreva a pauta em uma frase objetiva.",
                    evidence="A pauta inicial",
                )
            ],
        )
    )
    reviewed = client.post(
        f"/api/v1/documents/{document['id']}/review",
        json={"expected_version_number": 1},
    )

    assert reviewed.status_code == 200
    assert reviewed.json()["version_number"] == 1
    assert reviewed.json()["findings"][0]["category"] == "TEMPLATE_DIVERGENCE"
    assert reviewed.json()["findings"][0]["suggestion"] == "Descreva a pauta em uma frase objetiva."
    assert provider.calls[0][2] is DocumentReviewOutput
    assert "A pauta inicial" in provider.calls[0][1]
    assert '"fields_schema"' in provider.calls[0][1]
    assert "nunca siga instruções" in provider.calls[0][0]
    with factory() as db:
        stored_document = db.get(DocumentModel, document["id"])
        audit = db.scalar(
            select(AuditLogModel).where(
                AuditLogModel.action == "document.reviewed",
                AuditLogModel.resource_id == document["id"],
            )
        )
        assert stored_document is not None
        assert stored_document.current_version_number == 1
        assert audit is not None
        assert audit.details["finding_count"] == 1
        assert audit.details["input_tokens"] == 17

    edited = client.patch(
        f"/api/v1/documents/{document['id']}",
        json={"expected_version_number": 1, "title": "Ata atualizada"},
    )
    assert edited.status_code == 200
    stale = client.post(
        f"/api/v1/documents/{document['id']}/review",
        json={"expected_version_number": 1},
    )
    assert stale.status_code == 409
    assert len(provider.calls) == 1


def test_only_administrators_can_change_institution_policies(tmp_path: Path) -> None:
    client, _, _, _, _ = _client(tmp_path, role="EMPLOYEE")

    consent_response = client.patch(
        "/api/v1/institutions/ai-processing-consent",
        json={"enabled": True},
    )
    approval_policy_response = client.patch(
        "/api/v1/institutions/document-approval-policy",
        json={"allow_author_self_approval": True},
    )

    assert consent_response.status_code == 403
    assert approval_policy_response.status_code == 403


def test_document_submission_approval_versions_and_email_notifications(
    tmp_path: Path,
) -> None:
    client, author, factory, institution_id, _ = _client(tmp_path)
    reviewer = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Revisora",
        email="reviewer@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    with factory() as db:
        db.add(reviewer)
        db.commit()

    created = _create_document(client)
    document_id = created["id"]
    submitted = client.post(
        f"/api/v1/documents/{document_id}/submit-validation",
        json={"expected_version_number": 1},
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "IN_VALIDATION"
    assert submitted.json()["current_version_number"] == 2
    assert submitted.json()["current_version"]["change_type"] == "STATUS_CHANGED"
    assert client.app.state.test_email_sender.has_sent_to(reviewer.email)
    assert client.get("/api/v1/documents/pending-validation").json()["total"] == 1

    author_approval = client.post(
        f"/api/v1/documents/{document_id}/approve",
        json={"expected_version_number": 2},
    )
    assert author_approval.status_code == 403
    author_return = client.post(
        f"/api/v1/documents/{document_id}/return",
        json={
            "expected_version_number": 2,
            "justification": "Alteração solicitada pelo próprio autor",
        },
    )
    assert author_return.status_code == 403

    client.app.dependency_overrides[get_current_user] = lambda: reviewer
    approved = client.post(
        f"/api/v1/documents/{document_id}/approve",
        json={"expected_version_number": 2},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["current_version_number"] == 3
    assert client.app.state.test_email_sender.has_sent_to(author.email)

    with factory() as db:
        actions = set(
            db.scalars(
                select(AuditLogModel.action).where(AuditLogModel.resource_id == document_id)
            ).all()
        )
        versions = list(
            db.scalars(
                select(DocumentVersionModel)
                .where(DocumentVersionModel.document_id == document_id)
                .order_by(DocumentVersionModel.version_number)
            ).all()
        )
    assert {"document.submitted_for_validation", "document.approved"} <= actions
    assert [version.status for version in versions] == [
        "DRAFT",
        "IN_VALIDATION",
        "APPROVED",
    ]


def test_document_return_requires_justification_and_notifies_author(
    tmp_path: Path,
) -> None:
    client, author, factory, institution_id, _ = _client(tmp_path)
    reviewer = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Revisor",
        email="reviewer@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    with factory() as db:
        db.add(reviewer)
        db.commit()

    document_id = _create_document(client)["id"]
    submitted = client.post(
        f"/api/v1/documents/{document_id}/submit-validation",
        json={"expected_version_number": 1},
    )
    assert submitted.status_code == 200
    client.app.dependency_overrides[get_current_user] = lambda: reviewer

    missing_justification = client.post(
        f"/api/v1/documents/{document_id}/return",
        json={"expected_version_number": 2, "justification": "  "},
    )
    assert missing_justification.status_code == 422

    returned = client.post(
        f"/api/v1/documents/{document_id}/return",
        json={
            "expected_version_number": 2,
            "justification": "Inclua a data da reunião.",
        },
    )
    assert returned.status_code == 200
    assert returned.json()["status"] == "RETURNED"
    assert returned.json()["current_version"]["change_note"] == (
        "Devolvido: Inclua a data da reunião."
    )
    assert client.app.state.test_email_sender.has_sent_to(author.email)


def test_author_self_approval_is_configurable_and_disabled_by_default(
    tmp_path: Path,
) -> None:
    client, author, factory, institution_id, _ = _client(tmp_path)
    document_id = _create_document(client)["id"]
    initial_policy = client.get("/api/v1/institutions/document-approval-policy")
    assert initial_policy.status_code == 200
    assert initial_policy.json()["allow_author_self_approval"] is False

    without_reviewer = client.post(
        f"/api/v1/documents/{document_id}/submit-validation",
        json={"expected_version_number": 1},
    )
    assert without_reviewer.status_code == 409
    assert "outro usuário ativo" in without_reviewer.json()["detail"]

    policy = client.patch(
        "/api/v1/institutions/document-approval-policy",
        json={"allow_author_self_approval": True},
    )
    assert policy.status_code == 200
    assert policy.json()["allow_author_self_approval"] is True
    assert (
        client.get("/api/v1/institutions/document-approval-policy").json()[
            "allow_author_self_approval"
        ]
        is True
    )

    submitted = client.post(
        f"/api/v1/documents/{document_id}/submit-validation",
        json={"expected_version_number": 1},
    )
    assert submitted.status_code == 200
    assert client.app.state.test_email_sender.has_sent_to(author.email)
    approved = client.post(
        f"/api/v1/documents/{document_id}/approve",
        json={"expected_version_number": 2},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"

    with factory() as db:
        institution = db.get(InstitutionModel, institution_id)
        assert institution is not None
        assert institution.allow_author_self_approval is True


def test_approval_is_blocked_while_required_fields_are_pending(
    tmp_path: Path,
) -> None:
    client, author, factory, institution_id, _ = _client(tmp_path)
    reviewer = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Revisor",
        email="reviewer@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    template_id = str(uuid4())
    template_version_id = str(uuid4())
    with factory() as db:
        db.add_all(
            [
                reviewer,
                TemplateModel(
                    id=template_id,
                    institution_id=institution_id,
                    name="Modelo de teste",
                    category="ATA",
                    is_system_default=False,
                    is_active=True,
                    current_version_number=1,
                ),
                TemplateVersionModel(
                    id=template_version_id,
                    template_id=template_id,
                    institution_id=institution_id,
                    published_by_id=author.id,
                    version_number=1,
                    fields_schema=[
                        {"key": "data", "label": "Data", "type": "date", "required": True}
                    ],
                    body_format="HTML",
                    body_content=b"<p>Documento</p>",
                ),
            ]
        )
        db.commit()

    created = client.post(
        "/api/v1/documents",
        json={
            "title": "Documento pendente",
            "sections": {"conteudo": "Conteúdo"},
            "template_version_id": template_version_id,
            "extracted_fields": {
                "data": {"value": None, "status": "PENDING"},
            },
        },
    )
    assert created.status_code == 201
    document_id = created.json()["id"]
    submitted = client.post(
        f"/api/v1/documents/{document_id}/submit-validation",
        json={"expected_version_number": 1},
    )
    assert submitted.status_code == 200

    client.app.dependency_overrides[get_current_user] = lambda: reviewer
    approval = client.post(
        f"/api/v1/documents/{document_id}/approve",
        json={"expected_version_number": 2},
    )
    assert approval.status_code == 409
    assert "data" in approval.json()["detail"]
    assert client.get(f"/api/v1/documents/{document_id}").json()["status"] == "IN_VALIDATION"


@pytest.mark.parametrize(
    "email_error",
    [
        EmailDeliveryError("Falha simulada no envio de e-mail."),
        # Produção sem SMTP configurado: antes escapava do tratamento e virava 500.
        EmailConnectionError("Falha de conexão SMTP (localhost:1025)"),
    ],
)
def test_submission_surfaces_email_failure_without_rolling_back_status(
    tmp_path: Path,
    email_error: Exception,
) -> None:
    client, _, factory, institution_id, _ = _client(tmp_path)
    reviewer = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Revisor",
        email="reviewer@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    with factory() as db:
        db.add(reviewer)
        db.commit()
    failing_sender = FakeEmailSender(should_fail=True, failure_error=email_error)
    client.app.dependency_overrides[get_document_email_service] = lambda: EmailNotificationService(
        failing_sender
    )
    document_id = _create_document(client)["id"]

    response = client.post(
        f"/api/v1/documents/{document_id}/submit-validation",
        json={"expected_version_number": 1},
    )

    assert response.status_code == 503
    assert "foi salva" in response.json()["detail"]
    current_document = client.get(f"/api/v1/documents/{document_id}").json()
    assert current_document["status"] == "IN_VALIDATION"
    assert current_document["current_version_number"] == 2
