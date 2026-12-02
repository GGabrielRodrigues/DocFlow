from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from docflow.api.routers.auth import get_current_user
from docflow.application.media import MediaUploadService
from docflow.core.config import Settings
from docflow.domain.media import UploadRequest
from docflow.infra.database.models import Base, MediaModel, UserModel
from docflow.infra.database.session import create_session_factory
from docflow.infra.database.upload_sessions import SqlAlchemyUploadSessionRepository
from docflow.infra.storage import InMemoryObjectStorage
from docflow.main import create_app

HEADERS = {"Authorization": "Bearer test-token"}
INIT_PAYLOAD = {
    "filename": "reuniao.mp4",
    "content_type": "video/mp4",
    "size_bytes": 60_000_000,
    "duration_seconds": 120,
}


def _author(institution_id: str) -> UserModel:
    return UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Autor",
        email="autor@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )


def _client(database_url: str, storage: InMemoryObjectStorage, author: UserModel) -> TestClient:
    """Cada chamada simula um processo novo da API (novo app e novo MediaUploadService)."""
    app = create_app(Settings(database_url=database_url), storage=storage)
    app.dependency_overrides[get_current_user] = lambda: author
    return TestClient(app)


def _request() -> UploadRequest:
    return UploadRequest.create(**INIT_PAYLOAD)  # type: ignore[arg-type]


def test_upload_resumes_after_api_restart(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'uploads.db'}"
    # O storage (Silo) sobrevive ao reinício da API; só o processo é recriado.
    storage = InMemoryObjectStorage()
    author = _author(str(uuid4()))

    before_restart = _client(database_url, storage, author)
    init = before_restart.post("/api/v1/media/uploads/init", headers=HEADERS, json=INIT_PAYLOAD)
    assert init.status_code == 201
    media_id = init.json()["media_id"]
    first = before_restart.post(
        f"/api/v1/media/{media_id}/uploads/presign-parts",
        headers=HEADERS,
        json={"part_numbers": [1]},
    )
    assert first.status_code == 200

    after_restart = _client(database_url, storage, author)
    second = after_restart.post(
        f"/api/v1/media/{media_id}/uploads/presign-parts",
        headers=HEADERS,
        json={"part_numbers": [2]},
    )
    assert second.status_code == 200
    assert second.json()["parts"][0]["part_number"] == 2

    completed = after_restart.post(
        f"/api/v1/media/{media_id}/uploads/complete",
        headers=HEADERS,
        json={
            "parts": [
                {"part_number": 1, "etag": "etag-1"},
                {"part_number": 2, "etag": "etag-2"},
            ]
        },
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "PROCESSING"
    session_factory = create_session_factory(Settings(database_url=database_url))
    with session_factory() as db:
        media = db.get(MediaModel, media_id)
        assert media is not None
        assert media.status == "PROCESSING"


def test_upload_abort_after_api_restart(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'uploads.db'}"
    storage = InMemoryObjectStorage()
    author = _author(str(uuid4()))
    init = _client(database_url, storage, author).post(
        "/api/v1/media/uploads/init", headers=HEADERS, json=INIT_PAYLOAD
    )
    media_id = init.json()["media_id"]

    after_restart = _client(database_url, storage, author)
    aborted = after_restart.post(f"/api/v1/media/{media_id}/uploads/abort", headers=HEADERS)

    assert aborted.status_code == 204
    assert storage.uploads == {}
    again = after_restart.post(
        f"/api/v1/media/{media_id}/uploads/presign-parts",
        headers=HEADERS,
        json={"part_numbers": [1]},
    )
    assert again.status_code == 404


def test_persisted_session_is_scoped_to_institution(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'uploads.db'}"
    storage = InMemoryObjectStorage()
    init = _client(database_url, storage, _author(str(uuid4()))).post(
        "/api/v1/media/uploads/init", headers=HEADERS, json=INIT_PAYLOAD
    )
    media_id = init.json()["media_id"]

    other_institution = _client(database_url, storage, _author(str(uuid4())))
    response = other_institution.post(
        f"/api/v1/media/{media_id}/uploads/presign-parts",
        headers=HEADERS,
        json={"part_numbers": [1]},
    )

    assert response.status_code == 404


def test_upload_session_actions_require_owner_or_admin(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'uploads.db'}"
    storage = InMemoryObjectStorage()
    owner = _author(str(uuid4()))
    init = _client(database_url, storage, owner).post(
        "/api/v1/media/uploads/init", headers=HEADERS, json=INIT_PAYLOAD
    )
    media_id = init.json()["media_id"]

    other_employee = _client(database_url, storage, _author(owner.institution_id))
    presigned = other_employee.post(
        f"/api/v1/media/{media_id}/uploads/presign-parts",
        headers=HEADERS,
        json={"part_numbers": [1]},
    )
    completed = other_employee.post(
        f"/api/v1/media/{media_id}/uploads/complete",
        headers=HEADERS,
        json={
            "parts": [
                {"part_number": 1, "etag": "etag-1"},
                {"part_number": 2, "etag": "etag-2"},
            ]
        },
    )
    aborted = other_employee.post(
        f"/api/v1/media/{media_id}/uploads/abort",
        headers=HEADERS,
    )

    assert presigned.status_code == 403
    assert completed.status_code == 403
    assert aborted.status_code == 403
    assert len(storage.uploads) == 1
    assert storage.objects == {}

    admin = _author(owner.institution_id)
    admin.role = "ADMIN"
    admin_client = _client(database_url, storage, admin)
    admin_presigned = admin_client.post(
        f"/api/v1/media/{media_id}/uploads/presign-parts",
        headers=HEADERS,
        json={"part_numbers": [1]},
    )
    admin_aborted = admin_client.post(
        f"/api/v1/media/{media_id}/uploads/abort",
        headers=HEADERS,
    )

    assert admin_presigned.status_code == 200
    assert admin_aborted.status_code == 204
    assert storage.uploads == {}


def test_expired_sessions_are_hidden_and_cleaned_up(tmp_path: Path) -> None:
    session_factory = create_session_factory(
        Settings(database_url=f"sqlite:///{tmp_path / 'uploads.db'}")
    )
    Base.metadata.create_all(session_factory.kw["bind"])
    storage = InMemoryObjectStorage()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    service = MediaUploadService(
        storage,
        sessions=SqlAlchemyUploadSessionRepository(session_factory),
        clock=lambda: now,
    )
    expiring = service.start(uuid4(), _request())
    completed = service.start(uuid4(), _request())
    service.complete(
        completed.media_id,
        [{"part_number": 1, "etag": "a"}, {"part_number": 2, "etag": "b"}],
    )

    later = MediaUploadService(
        storage,
        sessions=SqlAlchemyUploadSessionRepository(session_factory),
        clock=lambda: now + timedelta(hours=25),
    )
    assert later.find(expiring.media_id) is None
    fresh = later.start(uuid4(), _request())

    removed = later.cleanup_expired_sessions()

    assert set(removed) == {expiring.media_id, completed.media_id}
    assert expiring.upload_id not in storage.uploads
    assert fresh.upload_id in storage.uploads
    assert later.sessions.get(expiring.media_id) is None
    assert later.sessions.get(fresh.media_id) is not None


def test_sql_repository_round_trips_session(tmp_path: Path) -> None:
    session_factory = create_session_factory(
        Settings(database_url=f"sqlite:///{tmp_path / 'uploads.db'}")
    )
    Base.metadata.create_all(session_factory.kw["bind"])
    author_id = uuid4()
    service = MediaUploadService(
        InMemoryObjectStorage(),
        bucket="bucket-x",
        sessions=SqlAlchemyUploadSessionRepository(session_factory),
    )
    created = service.start(uuid4(), _request(), author_id)

    loaded = SqlAlchemyUploadSessionRepository(session_factory).get(created.media_id)

    assert loaded == created
    assert loaded is not None
    assert loaded.author_id == author_id
    assert loaded.bucket == "bucket-x"
    assert isinstance(loaded.media_id, UUID)


def test_migration_creates_and_drops_upload_sessions_table(tmp_path: Path) -> None:
    database_url = f"sqlite:///{str(tmp_path / 'migration.db').replace(chr(92), '/')}"
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "0012_media_upload_sessions")
    engine = create_engine(database_url)
    try:
        assert "media_upload_sessions" in inspect(engine).get_table_names()
        command.downgrade(config, "0011_meeting_minutes_extraction_fields")
        assert "media_upload_sessions" not in inspect(engine).get_table_names()
    finally:
        engine.dispose()
