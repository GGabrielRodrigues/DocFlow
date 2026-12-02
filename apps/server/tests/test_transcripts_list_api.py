from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from docflow.api.routers.auth import get_current_user
from docflow.core.config import Settings
from docflow.infra.database.models import (
    InstitutionModel,
    MediaModel,
    MediaShareModel,
    SpeakerModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.storage import InMemoryObjectStorage
from docflow.main import create_app


@dataclass
class Scenario:
    app: FastAPI
    client: TestClient
    storage: InMemoryObjectStorage
    institution_id: str
    other_institution_id: str
    admin: UserModel
    author: UserModel
    colleague: UserModel
    outsider: UserModel
    media_id: str
    other_media_id: str
    foreign_media_id: str
    old_transcript_id: str
    latest_transcript_id: str
    other_transcript_id: str
    foreign_transcript_id: str

    def login_as(self, user: UserModel) -> None:
        self.app.dependency_overrides[get_current_user] = lambda: user


def _user(institution_id: str, name: str, role: str = "EMPLOYEE") -> UserModel:
    return UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name=name,
        email=f"{uuid4().hex[:8]}@example.com",
        password_hash="test",
        role=role,
        status="ACTIVE",
    )


def _media(institution_id: str, author_id: str, filename: str) -> MediaModel:
    media_id = str(uuid4())
    return MediaModel(
        id=media_id,
        institution_id=institution_id,
        author_id=author_id,
        original_filename=filename,
        content_type="video/mp4",
        size_bytes=100,
        declared_duration_seconds=10,
        storage_bucket="media-raw",
        storage_key=f"{institution_id}/{media_id}/{filename}",
        multipart_upload_id="upload-id",
        status="READY",
        has_audio=True,
    )


def _transcript(institution_id: str, media_id: str, created_at: datetime) -> TranscriptModel:
    return TranscriptModel(
        id=str(uuid4()),
        institution_id=institution_id,
        media_id=media_id,
        language="pt-BR",
        version=1,
        created_at=created_at,
        updated_at=created_at,
    )


def _scenario(tmp_path: Path) -> Scenario:
    database_path = (tmp_path / "transcripts.db").resolve().as_posix()
    settings = Settings(database_url=f"sqlite:///{database_path}")
    storage = InMemoryObjectStorage()
    app = create_app(settings, storage=storage)
    factory = create_session_factory(settings)

    institution_id = str(uuid4())
    other_institution_id = str(uuid4())
    admin = _user(institution_id, "Administradora", role="ADMIN")
    author = _user(institution_id, "Autora")
    colleague = _user(institution_id, "Colega")
    outsider = _user(other_institution_id, "Externo", role="ADMIN")

    media = _media(institution_id, author.id, "reuniao.mp4")
    other_media = _media(institution_id, colleague.id, "conselho.mp4")
    foreign_media = _media(other_institution_id, outsider.id, "externa.mp4")

    now = datetime.now(UTC)
    old_transcript = _transcript(institution_id, media.id, now - timedelta(hours=2))
    latest_transcript = _transcript(institution_id, media.id, now - timedelta(hours=1))
    other_transcript = _transcript(institution_id, other_media.id, now)
    foreign_transcript = _transcript(other_institution_id, foreign_media.id, now)

    with factory() as db:
        for index, identifier in enumerate((institution_id, other_institution_id)):
            db.add(
                InstitutionModel(
                    id=identifier,
                    name=f"Instituição {index}",
                    institution_type="SCHOOL",
                    cnpj=f"1122233300018{index}",
                    email=f"instituicao{index}@example.com",
                )
            )
        db.flush()
        db.add_all([admin, author, colleague, outsider])
        db.flush()
        db.add_all([media, other_media, foreign_media])
        db.flush()
        for item in (media, other_media, foreign_media):
            storage.objects[(item.storage_bucket, item.storage_key)] = {}
        db.add_all([old_transcript, latest_transcript, other_transcript, foreign_transcript])
        db.flush()
        speaker_a = SpeakerModel(
            id=str(uuid4()),
            institution_id=institution_id,
            transcript_id=latest_transcript.id,
            name="Falante 1",
        )
        speaker_b = SpeakerModel(
            id=str(uuid4()),
            institution_id=institution_id,
            transcript_id=latest_transcript.id,
            name="Falante 2",
        )
        db.add_all([speaker_a, speaker_b])
        db.flush()
        merged = SpeakerModel(
            id=str(uuid4()),
            institution_id=institution_id,
            transcript_id=latest_transcript.id,
            name="Falante 3",
            merged_into_id=speaker_a.id,
        )
        db.add(merged)
        db.add_all(
            [
                TranscriptSegmentModel(
                    id=str(uuid4()),
                    institution_id=institution_id,
                    transcript_id=latest_transcript.id,
                    speaker_id=speaker_a.id,
                    start_ms=index * 1000,
                    end_ms=index * 1000 + 900,
                    text=f"Trecho {index}",
                    confidence=0.9,
                )
                for index in range(3)
            ]
        )
        db.commit()

    scenario = Scenario(
        app=app,
        client=TestClient(app),
        storage=storage,
        institution_id=institution_id,
        other_institution_id=other_institution_id,
        admin=admin,
        author=author,
        colleague=colleague,
        outsider=outsider,
        media_id=media.id,
        other_media_id=other_media.id,
        foreign_media_id=foreign_media.id,
        old_transcript_id=old_transcript.id,
        latest_transcript_id=latest_transcript.id,
        other_transcript_id=other_transcript.id,
        foreign_transcript_id=foreign_transcript.id,
    )
    scenario.login_as(author)
    return scenario


def _ids(response_json: dict[str, object]) -> list[str]:
    items = response_json["items"]
    assert isinstance(items, list)
    return [item["id"] for item in items]


def test_list_transcripts_paginated_with_contract_shape(tmp_path: Path) -> None:
    scenario = _scenario(tmp_path)
    scenario.login_as(scenario.admin)

    response = scenario.client.get("/api/v1/transcripts", params={"page_size": 2})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["page_size"] == 2
    assert body["total_pages"] == 2
    assert _ids(body) == [scenario.other_transcript_id, scenario.latest_transcript_id]
    latest = body["items"][1]
    assert latest["media_id"] == scenario.media_id
    assert latest["media_filename"] == "reuniao.mp4"
    assert latest["language"] == "pt-BR"
    assert latest["version"] == 1
    assert latest["speakers_count"] == 2
    assert latest["segments_count"] == 3

    second_page = scenario.client.get("/api/v1/transcripts", params={"page": 2, "page_size": 2})
    assert second_page.status_code == 200
    assert _ids(second_page.json()) == [scenario.old_transcript_id]

    ascending = scenario.client.get("/api/v1/transcripts", params={"sort_order": "asc"})
    assert _ids(ascending.json())[0] == scenario.old_transcript_id

    searched = scenario.client.get("/api/v1/transcripts", params={"search": "consel"})
    assert _ids(searched.json()) == [scenario.other_transcript_id]


def test_list_transcripts_filters_by_media(tmp_path: Path) -> None:
    scenario = _scenario(tmp_path)

    response = scenario.client.get("/api/v1/transcripts", params={"media_id": scenario.media_id})

    assert response.status_code == 200
    assert _ids(response.json()) == [
        scenario.latest_transcript_id,
        scenario.old_transcript_id,
    ]
    assert response.json()["total"] == 2


def test_list_transcripts_respects_media_access(tmp_path: Path) -> None:
    scenario = _scenario(tmp_path)

    # Autora só vê as transcrições da própria mídia.
    own = scenario.client.get("/api/v1/transcripts")
    assert set(_ids(own.json())) == {
        scenario.latest_transcript_id,
        scenario.old_transcript_id,
    }

    # Funcionário sem compartilhamento não vê nem filtra a mídia da autora.
    scenario.login_as(scenario.colleague)
    unshared = scenario.client.get("/api/v1/transcripts")
    assert _ids(unshared.json()) == [scenario.other_transcript_id]
    denied = scenario.client.get("/api/v1/transcripts", params={"media_id": scenario.media_id})
    assert denied.status_code == 403

    # Após o compartilhamento, passa a ver.
    factory = create_session_factory(
        Settings(database_url=f"sqlite:///{(tmp_path / 'transcripts.db').resolve().as_posix()}")
    )
    with factory() as db:
        db.add(MediaShareModel(media_id=scenario.media_id, user_id=scenario.colleague.id))
        db.commit()
    shared = scenario.client.get("/api/v1/transcripts", params={"media_id": scenario.media_id})
    assert shared.status_code == 200
    assert shared.json()["total"] == 2


def test_list_transcripts_isolated_between_institutions(tmp_path: Path) -> None:
    scenario = _scenario(tmp_path)
    scenario.login_as(scenario.outsider)

    response = scenario.client.get("/api/v1/transcripts")
    assert response.status_code == 200
    assert _ids(response.json()) == [scenario.foreign_transcript_id]

    cross = scenario.client.get("/api/v1/transcripts", params={"media_id": scenario.media_id})
    assert cross.status_code == 404

    scenario.login_as(scenario.admin)
    own = scenario.client.get("/api/v1/transcripts")
    assert scenario.foreign_transcript_id not in _ids(own.json())
    foreign = scenario.client.get(
        "/api/v1/transcripts", params={"media_id": scenario.foreign_media_id}
    )
    assert foreign.status_code == 404


def test_list_transcripts_requires_authentication(tmp_path: Path) -> None:
    scenario = _scenario(tmp_path)
    scenario.app.dependency_overrides.clear()

    assert scenario.client.get("/api/v1/transcripts").status_code == 401


def test_media_list_and_detail_expose_latest_transcript(tmp_path: Path) -> None:
    scenario = _scenario(tmp_path)
    scenario.login_as(scenario.admin)

    listing = scenario.client.get("/api/v1/media")
    assert listing.status_code == 200
    latest_by_media = {item["id"]: item["latest_transcript_id"] for item in listing.json()["items"]}
    assert latest_by_media == {
        scenario.media_id: scenario.latest_transcript_id,
        scenario.other_media_id: scenario.other_transcript_id,
    }

    detail = scenario.client.get(f"/api/v1/media/{scenario.media_id}")
    assert detail.status_code == 200
    assert detail.json()["latest_transcript_id"] == scenario.latest_transcript_id

    scenario.login_as(scenario.outsider)
    foreign = scenario.client.get(f"/api/v1/media/{scenario.foreign_media_id}")
    assert foreign.status_code == 200
    assert foreign.json()["latest_transcript_id"] == scenario.foreign_transcript_id


def test_media_without_transcript_has_null_latest_transcript(tmp_path: Path) -> None:
    scenario = _scenario(tmp_path)
    factory = create_session_factory(
        Settings(database_url=f"sqlite:///{(tmp_path / 'transcripts.db').resolve().as_posix()}")
    )
    fresh = _media(scenario.institution_id, scenario.author.id, "nova.mp4")
    with factory() as db:
        db.add(fresh)
        db.commit()
    scenario.storage.objects[(fresh.storage_bucket, fresh.storage_key)] = {}

    detail = scenario.client.get(f"/api/v1/media/{fresh.id}")
    assert detail.status_code == 200
    assert detail.json()["latest_transcript_id"] is None
    listing = scenario.client.get("/api/v1/media")
    item = next(item for item in listing.json()["items"] if item["id"] == fresh.id)
    assert item["latest_transcript_id"] is None


def test_transcript_routes_respect_media_access(tmp_path: Path) -> None:
    scenario = _scenario(tmp_path)
    transcript_id = scenario.latest_transcript_id
    routes = (
        f"/api/v1/transcripts/{transcript_id}",
        f"/api/v1/transcripts/{transcript_id}/segments",
        f"/api/v1/transcripts/{transcript_id}/edits",
        f"/api/v1/transcripts/{transcript_id}/export?format=txt",
    )

    # Funcionário da mesma instituição sem compartilhamento: 404 em leitura e exportação.
    scenario.login_as(scenario.colleague)
    for route in routes:
        assert scenario.client.get(route).status_code == 404, route

    # Administrador e autora continuam com acesso.
    for user in (scenario.admin, scenario.author):
        scenario.login_as(user)
        for route in routes:
            assert scenario.client.get(route).status_code == 200, route

    # Após o compartilhamento, o funcionário passa a acessar.
    factory = create_session_factory(
        Settings(database_url=f"sqlite:///{(tmp_path / 'transcripts.db').resolve().as_posix()}")
    )
    with factory() as db:
        db.add(MediaShareModel(media_id=scenario.media_id, user_id=scenario.colleague.id))
        db.commit()
    scenario.login_as(scenario.colleague)
    for route in routes:
        assert scenario.client.get(route).status_code == 200, route
