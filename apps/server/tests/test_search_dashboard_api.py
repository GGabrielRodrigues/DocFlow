from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.application.search import make_snippet, search_terms
from docflow.core.config import Settings
from docflow.domain.jobs import JobState, JobType
from docflow.infra.database.models import (
    AuditLogModel,
    DocumentModel,
    DocumentVersionModel,
    InstitutionModel,
    JobModel,
    MediaModel,
    MediaShareModel,
    SpeakerModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.llm import FakeLLMProvider
from docflow.main import create_app

BASE_TIME = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)


@dataclass
class World:
    client: TestClient
    factory: sessionmaker[Session]
    current: dict[str, UserModel]
    users: dict[str, UserModel] = field(default_factory=dict)
    ids: dict[str, str] = field(default_factory=dict)

    def act_as(self, name: str) -> TestClient:
        self.current["user"] = self.users[name]
        return self.client


def _institution(db: Session, cnpj: str) -> str:
    institution_id = str(uuid4())
    db.add(
        InstitutionModel(
            id=institution_id,
            name=f"Instituição {cnpj}",
            institution_type="SCHOOL",
            cnpj=cnpj,
            email=f"{cnpj}@example.com",
        )
    )
    return institution_id


def _user(db: Session, institution_id: str, name: str, role: str) -> UserModel:
    user = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name=name,
        email=f"{name.lower()}-{uuid4().hex[:6]}@example.com",
        password_hash="test",
        role=role,
        status="ACTIVE",
    )
    db.add(user)
    return user


def _media(
    db: Session,
    institution_id: str,
    author: UserModel,
    filename: str,
    *,
    status: str = "READY",
    minutes: int = 0,
) -> str:
    media_id = str(uuid4())
    db.add(
        MediaModel(
            id=media_id,
            institution_id=institution_id,
            author_id=author.id,
            original_filename=filename,
            content_type="video/mp4",
            size_bytes=100,
            declared_duration_seconds=10,
            storage_bucket="media-raw",
            storage_key=f"{institution_id}/{media_id}/{filename}",
            multipart_upload_id="upload-id",
            status=status,
            created_at=BASE_TIME + timedelta(minutes=minutes),
        )
    )
    return media_id


def _transcript(
    db: Session,
    institution_id: str,
    media_id: str,
    segments: list[tuple[str, str]],
    *,
    minutes: int = 0,
) -> str:
    transcript_id = str(uuid4())
    db.add(
        TranscriptModel(
            id=transcript_id,
            institution_id=institution_id,
            media_id=media_id,
            created_at=BASE_TIME + timedelta(minutes=minutes),
            updated_at=BASE_TIME + timedelta(minutes=minutes),
        )
    )
    # Sem `relationship` entre os modelos: o flush garante a ordem das FKs no Postgres.
    db.flush()
    speakers: dict[str, str] = {}
    for index, (speaker_name, content) in enumerate(segments):
        if speaker_name not in speakers:
            speakers[speaker_name] = str(uuid4())
            db.add(
                SpeakerModel(
                    id=speakers[speaker_name],
                    institution_id=institution_id,
                    transcript_id=transcript_id,
                    name=speaker_name,
                )
            )
            db.flush()
        db.add(
            TranscriptSegmentModel(
                id=str(uuid4()),
                institution_id=institution_id,
                transcript_id=transcript_id,
                speaker_id=speakers[speaker_name],
                start_ms=index * 1000,
                end_ms=index * 1000 + 900,
                text=content,
            )
        )
    return transcript_id


def _document(
    db: Session,
    institution_id: str,
    author: UserModel,
    title: str,
    status: str,
    sections: dict[str, str],
    *,
    minutes: int = 0,
) -> str:
    document_id = str(uuid4())
    db.add(
        DocumentModel(
            id=document_id,
            institution_id=institution_id,
            author_id=author.id,
            title=title,
            status=status,
            current_version_number=2,
            updated_at=BASE_TIME + timedelta(minutes=minutes),
        )
    )
    db.flush()
    # Versão antiga com outro conteúdo: a busca considera só a versão atual.
    for number, content in ((1, {"pauta": "conteúdo obsoleto zebra"}), (2, sections)):
        db.add(
            DocumentVersionModel(
                id=str(uuid4()),
                institution_id=institution_id,
                document_id=document_id,
                editor_id=author.id,
                version_number=number,
                title=title,
                sections=content,
                extracted_fields={},
                status=status,
                change_type="CREATED" if number == 1 else "EDITED",
            )
        )
    return document_id


@pytest.fixture
def world(tmp_path: Path) -> World:
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'search.db').resolve().as_posix()}")
    app = create_app(settings, llm_provider=FakeLLMProvider())
    factory = create_session_factory(settings)
    current: dict[str, UserModel] = {}
    app.dependency_overrides[get_current_user] = lambda: current["user"]
    w = World(client=TestClient(app), factory=factory, current=current)

    with factory() as db:
        inst = _institution(db, "11222333000181")
        other_inst = _institution(db, "11444777000161")
        db.flush()
        admin = _user(db, inst, "Ana", "ADMIN")
        bruno = _user(db, inst, "Bruno", "EMPLOYEE")
        carla = _user(db, inst, "Carla", "EMPLOYEE")
        outsider = _user(db, other_inst, "Otto", "ADMIN")
        db.flush()
        w.users.update(admin=admin, bruno=bruno, carla=carla, outsider=outsider)

        # Mídias: Bruno é dono de uma e recebeu outra de Carla; a terceira é só de Carla.
        bruno_media = _media(db, inst, bruno, "reuniao_conselho.mp4", minutes=1)
        shared_media = _media(db, inst, carla, "reuniao_pais.mp4", minutes=2)
        private_media = _media(
            db, inst, carla, "reuniao_privada.mp4", status="PROCESSING", minutes=3
        )
        other_media = _media(db, other_inst, outsider, "reuniao_externa.mp4", minutes=4)
        db.flush()
        db.add(MediaShareModel(id=str(uuid4()), media_id=shared_media, user_id=bruno.id))

        _transcript(
            db,
            inst,
            bruno_media,
            [("Marina", "Abertura da sessão"), ("Diretor", "Aprovado o orçamento escolar")],
            minutes=5,
        )
        _transcript(db, inst, shared_media, [("Joana", "Orçamento da festa junina")], minutes=6)
        _transcript(db, inst, private_media, [("Paulo", "Orçamento sigiloso")], minutes=7)
        _transcript(db, other_inst, other_media, [("Otto", "Orçamento externo")], minutes=8)

        bruno_draft = _document(
            db,
            inst,
            bruno,
            "Ata do conselho",
            "DRAFT",
            {"pauta": "Discussão do orçamento anual da escola"},
            minutes=10,
        )
        carla_draft = _document(
            db,
            inst,
            carla,
            "Ofício rascunho",
            "DRAFT",
            {"corpo": "Orçamento reservado"},
            minutes=11,
        )
        carla_validation = _document(
            db,
            inst,
            carla,
            "Prestação de contas",
            "IN_VALIDATION",
            {"corpo": "Relatório do orçamento executado"},
            minutes=12,
        )
        _document(db, inst, carla, "Ata aprovada", "APPROVED", {"corpo": "Sem pauta"}, minutes=13)
        _document(db, inst, admin, "Ata devolvida", "RETURNED", {"corpo": "Revisar"}, minutes=14)
        _document(
            db,
            other_inst,
            outsider,
            "Orçamento externo",
            "DRAFT",
            {"corpo": "Orçamento de outra instituição"},
            minutes=15,
        )

        for requester, state, resource in (
            (bruno, JobState.PROCESSING, bruno_media),
            (carla, JobState.QUEUED, private_media),
            (carla, JobState.COMPLETED, shared_media),
            (outsider, JobState.PROCESSING, other_media),
        ):
            db.add(
                JobModel(
                    id=str(uuid4()),
                    institution_id=requester.institution_id,
                    requested_by_id=requester.id,
                    type=JobType.TRANSCRIPTION.value,
                    state=state.value,
                    progress=40,
                    attempts=1,
                    resource_type="MEDIA",
                    resource_id=resource,
                )
            )

        for minutes, actor, action in (
            (20, bruno, "document.created"),
            (21, carla, "document.submitted_for_validation"),
            (22, admin, "user_create"),
            (23, outsider, "user_create"),
        ):
            db.add(
                AuditLogModel(
                    id=str(uuid4()),
                    institution_id=actor.institution_id,
                    user_id=actor.id,
                    action=action,
                    resource_type="document",
                    resource_id=None,
                    details={"version": 1},
                    created_at=BASE_TIME + timedelta(minutes=minutes),
                )
            )
        db.commit()
        w.ids.update(
            bruno_media=bruno_media,
            shared_media=shared_media,
            private_media=private_media,
            other_media=other_media,
            bruno_draft=bruno_draft,
            carla_draft=carla_draft,
            carla_validation=carla_validation,
        )
    return w


def _titles(body: dict, kind: str) -> set[str]:
    return {item["title"] for item in body["items"] if item["type"] == kind}


def test_search_terms_and_snippet() -> None:
    assert search_terms("Orçamento, 2026! foo_bar") == ["orçamento", "2026", "foo", "bar"]
    assert search_terms("  ...  ") == []
    snippet = make_snippet("Início " + "x" * 200 + " Orcamento final", ["orçamento"])
    assert snippet is not None
    assert snippet.startswith("…")
    assert "Orcamento final" in snippet


def test_admin_search_covers_all_types_in_own_institution(world: World) -> None:
    response = world.act_as("admin").get("/api/v1/search", params={"q": "orçamento"})

    assert response.status_code == 200
    body = response.json()
    assert _titles(body, "document") == {
        "Ata do conselho",
        "Ofício rascunho",
        "Prestação de contas",
    }
    assert _titles(body, "transcript") == {
        "reuniao_conselho.mp4",
        "reuniao_pais.mp4",
        "reuniao_privada.mp4",
    }
    assert body["counts"] == {"document": 3, "media": 0, "transcript": 3}
    assert body["total"] == 6
    assert body["total_pages"] == 1
    # Mais recentes primeiro, intercalando tipos.
    dates = [item["updated_at"] for item in body["items"]]
    assert dates == sorted(dates, reverse=True)
    document = next(item for item in body["items"] if item["title"] == "Ata do conselho")
    assert document["status"] == "DRAFT"
    assert "orçamento" in document["snippet"]
    transcript = next(item for item in body["items"] if item["title"] == "reuniao_conselho.mp4")
    assert transcript["media_id"] == world.ids["bruno_media"]
    assert transcript["segment_start_ms"] == 1000
    assert "orçamento escolar" in transcript["snippet"]


def test_search_never_crosses_institutions(world: World) -> None:
    response = world.act_as("outsider").get("/api/v1/search", params={"q": "orçamento"})

    body = response.json()
    assert _titles(body, "document") == {"Orçamento externo"}
    assert _titles(body, "transcript") == {"reuniao_externa.mp4"}
    media = world.client.get("/api/v1/search", params={"q": "reuniao", "types": "media"}).json()
    assert _titles(media, "media") == {"reuniao_externa.mp4"}


def test_employee_search_respects_access_rules(world: World) -> None:
    client = world.act_as("bruno")

    body = client.get("/api/v1/search", params={"q": "orçamento"}).json()
    # Documentos: o próprio rascunho e o documento de outro autor em validação.
    assert _titles(body, "document") == {"Ata do conselho", "Prestação de contas"}
    # Transcrições: das mídias próprias e compartilhadas, nunca da mídia privada de Carla.
    assert _titles(body, "transcript") == {"reuniao_conselho.mp4", "reuniao_pais.mp4"}

    media = client.get("/api/v1/search", params={"q": "reuniao", "types": "media"}).json()
    assert _titles(media, "media") == {"reuniao_conselho.mp4", "reuniao_pais.mp4"}
    assert media["counts"]["media"] == 2


def test_search_filters_types_matches_prefix_speakers_and_current_version(world: World) -> None:
    client = world.act_as("admin")

    only_docs = client.get("/api/v1/search", params={"q": "orçam", "types": "document"}).json()
    assert {item["type"] for item in only_docs["items"]} == {"document"}
    assert only_docs["total"] == 3
    assert only_docs["counts"]["transcript"] == 3

    by_speaker = client.get("/api/v1/search", params={"q": "marina", "types": "transcript"}).json()
    assert _titles(by_speaker, "transcript") == {"reuniao_conselho.mp4"}

    # "zebra" existe só na versão 1 dos documentos: a busca usa a versão atual.
    assert client.get("/api/v1/search", params={"q": "zebra"}).json()["total"] == 0

    # Todos os termos precisam casar.
    both = client.get("/api/v1/search", params={"q": "orçamento festa"}).json()
    assert _titles(both, "transcript") == {"reuniao_pais.mp4"}
    assert both["counts"]["document"] == 0


def test_search_pagination_merges_types(world: World) -> None:
    client = world.act_as("admin")

    first = client.get("/api/v1/search", params={"q": "orçamento", "page_size": 4}).json()
    second = client.get(
        "/api/v1/search", params={"q": "orçamento", "page_size": 4, "page": 2}
    ).json()

    assert first["total"] == 6
    assert first["total_pages"] == 2
    assert len(first["items"]) == 4
    assert len(second["items"]) == 2
    ids = [item["id"] for item in first["items"] + second["items"]]
    assert len(set(ids)) == 6


def test_search_validation(world: World) -> None:
    client = world.act_as("admin")

    assert client.get("/api/v1/search", params={"q": ""}).status_code == 422
    assert client.get("/api/v1/search").status_code == 422
    invalid = client.get("/api/v1/search", params={"q": "ata", "types": "document,users"})
    assert invalid.status_code == 422
    empty = client.get("/api/v1/search", params={"q": "!!!"})
    assert empty.status_code == 200
    assert empty.json()["items"] == []
    assert empty.json()["total"] == 0


def test_search_requires_authentication(tmp_path: Path) -> None:
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'auth.db').resolve().as_posix()}")
    client = TestClient(create_app(settings, llm_provider=FakeLLMProvider()))

    assert client.get("/api/v1/search", params={"q": "ata"}).status_code == 401
    assert client.get("/api/v1/dashboard/summary").status_code == 401


def test_admin_dashboard_summary_covers_institution(world: World) -> None:
    response = world.act_as("admin").get("/api/v1/dashboard/summary")

    assert response.status_code == 200
    body = response.json()
    assert body["documents_by_status"] == {
        "DRAFT": 2,
        "IN_VALIDATION": 1,
        "APPROVED": 1,
        "RETURNED": 1,
    }
    assert body["documents_total"] == 5
    assert body["media_total"] == 3
    assert body["media_by_status"] == {"READY": 2, "PROCESSING": 1}
    assert body["media_processing"] == 1
    assert body["jobs_in_progress"] == 2
    assert {job["state"] for job in body["processing_jobs"]} == {"QUEUED", "PROCESSING"}
    assert {job["resource_name"] for job in body["processing_jobs"]} == {
        "reuniao_conselho.mp4",
        "reuniao_privada.mp4",
    }
    assert body["activity_scope"] == "institution"
    assert [item["action"] for item in body["recent_activity"]] == [
        "user_create",
        "document.submitted_for_validation",
        "document.created",
    ]
    assert body["recent_activity"][0]["user_name"] == "Ana"
    assert "quota_usage" not in body


def test_employee_dashboard_summary_is_scoped_to_user(world: World) -> None:
    body = world.act_as("bruno").get("/api/v1/dashboard/summary").json()

    # Próprio rascunho + documento de Carla em validação (mesma regra do detalhe).
    assert body["documents_by_status"] == {
        "DRAFT": 1,
        "IN_VALIDATION": 1,
        "APPROVED": 0,
        "RETURNED": 0,
    }
    assert body["media_total"] == 2
    assert body["media_processing"] == 0
    assert body["jobs_in_progress"] == 1
    assert body["processing_jobs"][0]["resource_id"] == world.ids["bruno_media"]
    assert body["activity_scope"] == "user"
    assert [item["action"] for item in body["recent_activity"]] == ["document.created"]


def test_dashboard_summary_isolated_between_institutions(world: World) -> None:
    body = world.act_as("outsider").get("/api/v1/dashboard/summary").json()

    assert body["documents_total"] == 1
    assert body["documents_by_status"]["DRAFT"] == 1
    assert body["media_total"] == 1
    assert body["jobs_in_progress"] == 1
    assert [item["action"] for item in body["recent_activity"]] == ["user_create"]
    assert body["recent_activity"][0]["user_name"] == "Otto"
