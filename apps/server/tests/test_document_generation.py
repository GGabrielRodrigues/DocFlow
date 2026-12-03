from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from google.genai.errors import APIError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.core.celery import create_celery_app
from docflow.core.config import Settings
from docflow.domain.document_generation import (
    DocumentGenerationOutput,
    GeneratedEvidenceReference,
    GeneratedFieldValue,
)
from docflow.domain.jobs import JobState, JobType
from docflow.domain.llm import LLMProviderUnavailableError
from docflow.infra.database.models import (
    AuditLogModel,
    DocumentModel,
    DocumentVersionModel,
    InstitutionModel,
    JobModel,
    MediaModel,
    TemplateModel,
    TemplateVersionModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.llm import FakeLLMProvider
from docflow.main import create_app
from docflow.tasks.jobs import MAX_DOCUMENT_GENERATION_RETRIES


def _environment(
    tmp_path: Path,
) -> tuple[TestClient, Settings, sessionmaker[Session], UserModel, UserModel, str, str, str]:
    institution_id = str(uuid4())
    admin = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Admin",
        email="admin@example.com",
        password_hash="test",
        role="ADMIN",
        status="ACTIVE",
    )
    employee = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Funcionário",
        email="employee@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'generation.db').resolve().as_posix()}",
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        llm_provider="fake",
    )
    provider = FakeLLMProvider()
    celery_app = create_celery_app(settings)
    app = create_app(settings, celery_app=celery_app, llm_provider=provider)
    app.dependency_overrides[get_current_user] = lambda: admin
    factory = create_session_factory(settings)

    template_id = str(uuid4())
    template_version_id = str(uuid4())
    media_id = str(uuid4())
    transcript_id = str(uuid4())
    first_segment_id = str(uuid4())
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
        db.add_all([admin, employee])
        db.flush()
        db.add(
            TemplateModel(
                id=template_id,
                institution_id=institution_id,
                created_by_id=admin.id,
                name="Ata gerada",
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
                published_by_id=admin.id,
                version_number=1,
                fields_schema=[
                    {
                        "key": "data_reuniao",
                        "label": "Data da reunião",
                        "type": "date",
                        "required": True,
                        "validation": {},
                    },
                    {
                        "key": "pauta",
                        "label": "Pauta",
                        "type": "text",
                        "required": True,
                        "validation": {},
                    },
                    {
                        "key": "responsavel",
                        "label": "Responsável",
                        "type": "text",
                        "required": True,
                        "validation": {},
                    },
                ],
                body_format="HTML",
                body_content=b"<h1>{{ pauta }}</h1>",
            )
        )
        db.add(
            MediaModel(
                id=media_id,
                institution_id=institution_id,
                author_id=admin.id,
                original_filename="reuniao.mp4",
                content_type="video/mp4",
                size_bytes=100,
                declared_duration_seconds=20,
                storage_bucket="media-raw",
                storage_key=f"{institution_id}/{media_id}/reuniao.mp4",
                multipart_upload_id="upload-id",
                status="READY",
                has_audio=True,
            )
        )
        db.add(
            TranscriptModel(
                id=transcript_id,
                institution_id=institution_id,
                media_id=media_id,
                language="pt-BR",
            )
        )
        db.add(
            TranscriptSegmentModel(
                id=first_segment_id,
                institution_id=institution_id,
                transcript_id=transcript_id,
                start_ms=5000,
                end_ms=12000,
                text="A assembleia ocorreu em 12 de maio de 2026.",
                confidence=0.98,
            )
        )
        db.commit()
    return (
        TestClient(app),
        settings,
        factory,
        admin,
        employee,
        institution_id,
        template_id,
        transcript_id,
    )


def test_document_generation_job_creates_draft_and_completes_pending_fields(
    tmp_path: Path,
    monkeypatch,
) -> None:
    client, settings, factory, admin, employee, institution_id, template_id, transcript_id = (
        _environment(tmp_path)
    )
    provider = FakeLLMProvider(input_tokens=42, output_tokens=28)
    with factory() as db:
        segment_id = db.scalar(select(TranscriptSegmentModel.id))
    assert segment_id is not None
    provider.responses.append(
        DocumentGenerationOutput(
            fields={
                "data_reuniao": GeneratedFieldValue(
                    value="2026-05-12",
                    status="FILLED",
                    confidence=0.97,
                    evidences=[
                        GeneratedEvidenceReference(
                            segment_id=segment_id,
                            quote="12 de maio de 2026",
                        )
                    ],
                ),
                "pauta": GeneratedFieldValue(
                    value="Aprovação do orçamento anual",
                    status="FILLED",
                    confidence=0.91,
                ),
                "responsavel": GeneratedFieldValue(
                    value=None,
                    status="PENDING",
                    missing_reason="A transcrição não identifica o responsável.",
                ),
            }
        )
    )

    import docflow.tasks.jobs as jobs_task

    monkeypatch.setattr(jobs_task, "create_llm_provider", lambda _: provider)
    monkeypatch.setattr(jobs_task, "_notify_job_result", lambda *args, **kwargs: None)

    request_body = {
        "template_id": template_id,
        "transcript_ids": [transcript_id],
        "extra_context": "A reunião foi convocada pela direção.",
    }
    no_consent = client.post("/api/v1/documents/generate", json=request_body)
    assert no_consent.status_code == 403

    client.app.dependency_overrides[get_current_user] = lambda: employee
    with factory() as db:
        institution = db.get(InstitutionModel, institution_id)
        assert institution is not None
        institution.ai_processing_enabled = True
        db.commit()
    forbidden = client.post("/api/v1/documents/generate", json=request_body)
    assert forbidden.status_code == 403

    client.app.dependency_overrides[get_current_user] = lambda: admin
    accepted = client.post(
        "/api/v1/documents/generate",
        json=request_body,
        headers={"Idempotency-Key": "document-generation-test"},
    )
    assert accepted.status_code == 202
    job_payload = accepted.json()
    assert job_payload["type"] == JobType.DOCUMENT_GENERATION.value
    assert job_payload["state"] == JobState.QUEUED.value
    assert not provider.calls

    duplicate = client.post(
        "/api/v1/documents/generate",
        json=request_body,
        headers={"Idempotency-Key": "document-generation-test"},
    )
    assert duplicate.status_code == 202
    assert duplicate.json()["id"] == job_payload["id"]

    celery_app = create_celery_app(settings)
    task = celery_app.tasks["docflow.tasks.jobs.run"]
    task.push_request(retries=0, id=job_payload["celery_task_id"])
    try:
        result = task.run(job_payload["id"], institution_id)
    finally:
        task.pop_request()

    assert result["status"] == "completed"
    assert result["document_id"] == job_payload["resource_id"]
    assert len(provider.calls) == 1
    assert "A assembleia ocorreu" in provider.calls[0][1]
    assert "A reunião foi convocada pela direção." in provider.calls[0][1]
    with factory() as db:
        job = db.get(JobModel, job_payload["id"])
        document = db.get(DocumentModel, job_payload["resource_id"])
        version = db.scalar(
            select(DocumentVersionModel).where(
                DocumentVersionModel.document_id == job_payload["resource_id"],
                DocumentVersionModel.version_number == 1,
            )
        )
        assert job is not None and job.state == JobState.COMPLETED.value
        assert document is not None
        assert document.status == "DRAFT"
        assert document.template_version_id is not None
        assert version is not None
        assert version.extracted_fields["data_reuniao"]["value"] == "2026-05-12"
        assert version.extracted_fields["data_reuniao"]["evidences"] == [
            {
                "transcript_id": transcript_id,
                "segment_id": segment_id,
                "start_ms": 5000,
                "end_ms": 12000,
                "quote": "12 de maio de 2026",
            }
        ]
        assert version.extracted_fields["pauta"]["status"] == "PENDING"
        assert version.extracted_fields["pauta"]["value"] is None
        assert version.extracted_fields["responsavel"]["status"] == "PENDING"
        audit = db.scalar(
            select(AuditLogModel).where(
                AuditLogModel.action == "document.generated",
                AuditLogModel.resource_id == document.id,
            )
        )
        assert audit is not None
        assert audit.details["input_tokens"] == 42
        assert audit.details["prompt_version"] == "wk06-ata-v1"

    invalid_value = client.patch(
        f"/api/v1/documents/{job_payload['resource_id']}/fields/responsavel",
        json={"expected_version_number": 1, "value": ["Joana"]},
    )
    assert invalid_value.status_code == 422

    completed = client.patch(
        f"/api/v1/documents/{job_payload['resource_id']}/fields/responsavel",
        json={"expected_version_number": 1, "value": "Joana"},
    )
    assert completed.status_code == 200
    assert completed.json()["current_version_number"] == 2
    assert completed.json()["status"] == "DRAFT"
    assert completed.json()["current_version"]["extracted_fields"]["responsavel"] == {
        "value": "Joana",
        "status": "FILLED",
        "confidence": 1.0,
        "evidences": [],
        "source": "USER",
        "filled_by_id": admin.id,
    }
    assert completed.json()["current_version"]["sections"]["responsavel"] == "Joana"
    with factory() as db:
        versions = list(
            db.scalars(
                select(DocumentVersionModel)
                .where(DocumentVersionModel.document_id == job_payload["resource_id"])
                .order_by(DocumentVersionModel.version_number)
            ).all()
        )
        assert len(versions) == 2
        assert versions[0].extracted_fields["responsavel"]["status"] == "PENDING"

    # O detalhe expõe os campos do modelo, para o editor do rascunho mostrar rótulos e status.
    detail = client.get(f"/api/v1/documents/{job_payload['resource_id']}").json()
    assert {field["key"]: field["type"] for field in detail["template_fields"]} == {
        "data_reuniao": "date",
        "pauta": "text",
        "responsavel": "text",
    }
    pending_sections = detail["current_version"]["sections"]
    assert pending_sections["pauta"].startswith("[PENDING:")

    # Editar no rascunho a seção de um campo pendente completa o campo.
    invalid_date = client.patch(
        f"/api/v1/documents/{job_payload['resource_id']}",
        json={
            "expected_version_number": 2,
            "sections": {**pending_sections, "data_reuniao": "12 de maio"},
        },
    )
    assert invalid_date.status_code == 422
    assert "Data da reunião" in invalid_date.json()["detail"]

    edited = client.patch(
        f"/api/v1/documents/{job_payload['resource_id']}",
        json={
            "expected_version_number": 2,
            "sections": {
                **pending_sections,
                "pauta": "Aprovação do orçamento anual",
                "data_reuniao": "13/05/2026",
            },
        },
    )
    assert edited.status_code == 200
    edited_version = edited.json()["current_version"]
    assert edited_version["extracted_fields"]["pauta"]["status"] == "FILLED"
    assert edited_version["extracted_fields"]["pauta"]["value"] == "Aprovação do orçamento anual"
    assert edited_version["extracted_fields"]["pauta"]["source"] == "USER"
    assert "missing_reason" not in edited_version["extracted_fields"]["pauta"]
    assert edited_version["extracted_fields"]["data_reuniao"]["value"] == "2026-05-13"
    assert edited_version["sections"]["data_reuniao"] == "2026-05-13"
    assert edited_version["extracted_fields"]["responsavel"]["status"] == "FILLED"


def test_document_generation_worker_logs_gemini_error(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    import docflow.tasks.jobs as jobs_task

    def fail_generation(coroutine) -> None:
        coroutine.close()
        try:
            raise APIError(
                400,
                {"error": {"message": "Schema inválido", "status": "INVALID_ARGUMENT"}},
            )
        except APIError as error:
            raise LLMProviderUnavailableError(
                "O Gemini não conseguiu concluir a solicitação"
            ) from error

    monkeypatch.setattr(
        jobs_task,
        "_load_document_generation_input",
        lambda *args: SimpleNamespace(category="ATA", generation_requests=None),
    )
    monkeypatch.setattr(jobs_task, "_update_progress", lambda *args: None)
    monkeypatch.setattr(jobs_task, "create_llm_provider", lambda _: object())
    monkeypatch.setattr(jobs_task, "_run_async", fail_generation)
    monkeypatch.setattr(jobs_task, "_is_job_canceled", lambda *args: False)
    monkeypatch.setattr(
        jobs_task,
        "_fail_document_generation",
        lambda *args: {"status": "failed"},
    )
    task = SimpleNamespace(request=SimpleNamespace(retries=MAX_DOCUMENT_GENERATION_RETRIES))

    with caplog.at_level(logging.ERROR, logger="docflow.jobs"):
        result = jobs_task._run_document_generation_job(
            task,
            Settings(),
            lambda: None,
            "job-id",
            "institution-id",
            {},
        )

    assert result["status"] == "failed"
    assert "job_id=job-id" in caplog.text
    assert "400 INVALID_ARGUMENT" in caplog.text
    assert "Schema inválido" in caplog.text
