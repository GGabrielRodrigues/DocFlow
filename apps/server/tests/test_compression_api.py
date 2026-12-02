from __future__ import annotations

import shutil
from pathlib import Path
from uuid import uuid4

import pytest

from docflow.api.routers.auth import get_current_user
from docflow.core.celery import VIDEO_COMPRESSION_TASK, create_celery_app
from docflow.core.config import Settings
from docflow.domain.jobs import JobState, JobType
from docflow.infra.database.models import (
    AuditLogModel,
    Base,
    JobModel,
    MediaModel,
    UsageRecordModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.storage import InMemoryObjectStorage
from docflow.main import create_app
from test_video_compression import make_video, requires_ffmpeg

# --- Pipeline e API ----------------------------------------------------------------------


def _settings(database_url: str) -> Settings:
    return Settings(
        database_url=database_url,
        celery_task_always_eager=True,
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        storage_endpoint="https://storage.example.test",
        storage_access_key="test-access-key",
        storage_secret_key="test-secret-key",
        compression_threads=1,
        compression_timeout_seconds=60,
    )


class _Env:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fixture: Path) -> None:
        from fastapi.testclient import TestClient

        import docflow.tasks.compression as compression_task

        self.uploaded: dict[str, Path] = {}
        self.deleted: list[str] = []
        env = self

        class FakeStorage:
            def __init__(self, **kwargs: object) -> None:
                pass

            def presign_object(self, *, bucket: str, key: str, expires_seconds: int = 900) -> str:
                # O worker lê a mídia pela "URL" (aqui, o caminho da fixture local).
                return str(fixture)

            def upload_file(self, *, bucket: str, key: str, path: Path, content_type: str) -> int:
                target = tmp_path / "storage" / key
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
                env.uploaded[key] = target
                return target.stat().st_size

            def delete_object(self, *, bucket: str, key: str) -> None:
                env.deleted.append(key)

        monkeypatch.setattr(compression_task, "S3ObjectStorage", FakeStorage)
        monkeypatch.setattr(compression_task, "_notify_job_result", lambda *a, **k: None)

        self.institution_id = str(uuid4())
        self.user = UserModel(
            id=str(uuid4()),
            institution_id=self.institution_id,
            name="Autora",
            email="autora@example.com",
            password_hash="test",
            role="EMPLOYEE",
            status="ACTIVE",
        )
        self.settings = _settings(f"sqlite:///{tmp_path / 'compression.db'}")
        self.celery_app = create_celery_app(self.settings)
        app = create_app(self.settings, storage=InMemoryObjectStorage(), celery_app=self.celery_app)
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.factory = create_session_factory(self.settings)
        Base.metadata.create_all(self.factory.kw["bind"])
        with self.factory() as db:
            db.add(
                UserModel(
                    id=self.user.id,
                    institution_id=self.institution_id,
                    name=self.user.name,
                    email=self.user.email,
                    password_hash="test",
                    role="EMPLOYEE",
                    status="ACTIVE",
                )
            )
            db.commit()
        self.client = TestClient(app)

    def add_media(self, **overrides: object) -> str:
        media_id = str(uuid4())
        values: dict[str, object] = {
            "id": media_id,
            "institution_id": self.institution_id,
            "author_id": self.user.id,
            "original_filename": "reuniao.mov",
            "content_type": "video/quicktime",
            "size_bytes": 50_000_000,
            "declared_duration_seconds": 2,
            "duration_seconds": 2.0,
            "video_codec": "h264",
            "audio_codec": "aac",
            "has_audio": True,
            "storage_bucket": "media-raw",
            "storage_key": f"{self.institution_id}/{media_id}/reuniao.mov",
            "multipart_upload_id": "upload-id",
            "status": "READY",
        }
        values.update(overrides)
        with self.factory() as db:
            db.add(MediaModel(**values))
            db.commit()
        return media_id


@requires_ffmpeg
def test_compression_request_creates_new_media_and_keeps_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = make_video(tmp_path / "fixture.mp4")
    env = _Env(tmp_path, monkeypatch, fixture)
    media_id = env.add_media()

    response = env.client.post(
        f"/api/v1/media/{media_id}/compress",
        headers={"Idempotency-Key": "compress-1"},
        json={"profile": "LIGHT"},
    )
    assert response.status_code == 202
    job = response.json()
    assert job["type"] == "VIDEO_COMPRESSION"
    assert job["state"] == "COMPLETED"
    assert job["progress_percent"] == 100
    assert job["resource_type"] == "MEDIA"
    assert job["resource_id"] == media_id
    compression = job["compression"]
    assert compression["profile"] == "LIGHT"
    assert compression["original_size_bytes"] == 50_000_000
    assert compression["output_filename"] == "reuniao-leve.mp4"
    output_media_id = compression["output_media_id"]
    output_key = f"{env.institution_id}/{output_media_id}/reuniao-leve.mp4"
    assert compression["output_size_bytes"] == env.uploaded[output_key].stat().st_size

    with env.factory() as db:
        original = db.get(MediaModel, media_id)
        assert original is not None
        assert original.storage_key.endswith("reuniao.mov")
        assert original.size_bytes == 50_000_000
        created = db.get(MediaModel, output_media_id)
        assert created is not None
        assert created.status == "READY"
        assert created.source_media_id == media_id
        assert created.author_id == env.user.id
        assert created.content_type == "video/mp4"
        assert created.video_codec == "h264"
        assert created.has_audio is True
        assert created.storage_key == output_key
        audit = db.query(AuditLogModel).filter_by(action="media.compressed").one()
        assert audit.resource_id == output_media_id
        # A nova mídia conta no armazenamento (BE-20); a compressão em si não tem cota.
        stored = db.query(UsageRecordModel).filter_by(source_id=output_media_id).one()
        assert stored.metric == "STORAGE_BYTES"
        assert stored.quantity == compression["output_size_bytes"]

    library = env.client.get("/api/v1/media")
    assert library.status_code == 200
    by_id = {item["id"]: item for item in library.json()["items"]}
    assert by_id[output_media_id]["source_media_id"] == media_id
    assert by_id[media_id]["source_media_id"] is None

    # O filtro por mídia continua achando o job pela mídia original.
    listing = env.client.get("/api/v1/jobs", params={"media_id": media_id})
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()["items"]] == [job["id"]]
    assert listing.json()["items"][0]["compression"]["output_media_id"] == output_media_id

    repeated = env.client.post(
        f"/api/v1/media/{media_id}/compress",
        headers={"Idempotency-Key": "compress-1"},
        json={"profile": "LIGHT"},
    )
    assert repeated.status_code == 202
    assert repeated.json()["id"] == job["id"]
    same_without_key = env.client.post(
        f"/api/v1/media/{media_id}/compress", json={"profile": "LIGHT"}
    )
    assert same_without_key.json()["id"] == job["id"]

    reused_key = env.client.post(
        f"/api/v1/media/{media_id}/compress",
        headers={"Idempotency-Key": "compress-1"},
        json={"profile": "AUDIO_ONLY"},
    )
    assert reused_key.status_code == 409

    audio = env.client.post(f"/api/v1/media/{media_id}/compress", json={"profile": "AUDIO_ONLY"})
    assert audio.status_code == 202
    assert audio.json()["id"] != job["id"]
    assert audio.json()["state"] == "COMPLETED"
    assert audio.json()["compression"]["output_filename"] == "reuniao-somente-audio.m4a"
    with env.factory() as db:
        audio_media = db.get(MediaModel, audio.json()["compression"]["output_media_id"])
        assert audio_media is not None
        assert audio_media.video_codec is None
        assert audio_media.content_type == "audio/mp4"


def test_compression_request_validation_and_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _Env(tmp_path, monkeypatch, tmp_path / "unused.mp4")
    audio_only = env.add_media(video_codec=None, original_filename="audio.m4a")
    processing = env.add_media(status="PROCESSING")
    other_user = env.add_media(author_id=None)

    assert (
        env.client.post(f"/api/v1/media/{audio_only}/compress", json={"profile": "LIGHT"})
    ).status_code == 422
    assert (
        env.client.post(f"/api/v1/media/{processing}/compress", json={"profile": "LIGHT"})
    ).status_code == 409
    assert (
        env.client.post(f"/api/v1/media/{other_user}/compress", json={"profile": "LIGHT"})
    ).status_code == 403
    assert (
        env.client.post(f"/api/v1/media/{uuid4()}/compress", json={"profile": "LIGHT"})
    ).status_code == 404
    assert (
        env.client.post(f"/api/v1/media/{audio_only}/compress", json={"profile": "ULTRA"})
    ).status_code == 422
    generic = env.client.post(
        "/api/v1/jobs", json={"type": "VIDEO_COMPRESSION", "media_id": audio_only}
    )
    assert generic.status_code == 422


@requires_ffmpeg
def test_compression_failure_is_persisted_and_reprocess_uses_cpu_task(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _Env(tmp_path, monkeypatch, tmp_path / "inexistente.mp4")
    media_id = env.add_media()
    job_id = str(uuid4())
    with env.factory() as db:
        db.add(
            JobModel(
                id=job_id,
                institution_id=env.institution_id,
                requested_by_id=env.user.id,
                type=JobType.VIDEO_COMPRESSION.value,
                state=JobState.QUEUED.value,
                progress=0,
                attempts=1,
                resource_type="MEDIA",
                resource_id=media_id,
                payload={"profile": "LIGHT", "original_size_bytes": 50_000_000},
            )
        )
        db.commit()

    task = env.celery_app.tasks[VIDEO_COMPRESSION_TASK]
    task.push_request(retries=2, id="compression-failure", is_eager=True)
    try:
        result = task.run(job_id, env.institution_id)
    finally:
        task.pop_request()
    assert result["status"] == "failed"
    with env.factory() as db:
        job = db.get(JobModel, job_id)
        assert job is not None
        assert job.state == JobState.FAILED.value
        assert job.error == "O FFmpeg não conseguiu comprimir a mídia"
        assert db.query(MediaModel).count() == 1
    assert env.uploaded == {}

    published: list[str] = []
    original_apply = task.apply_async

    def record_apply(*args: object, **kwargs: object) -> object:
        published.append(task.name)
        return original_apply(*args, **kwargs)

    monkeypatch.setattr(task, "apply_async", record_apply)
    with env.factory() as db:
        job = db.get(JobModel, job_id)
        assert job is not None
        job.payload = {"profile": "ULTRA", "original_size_bytes": 50_000_000}
        db.commit()
    reprocessed = env.client.post(f"/api/v1/jobs/{job_id}/reprocess")
    assert reprocessed.status_code == 200
    assert published == [VIDEO_COMPRESSION_TASK]
    assert reprocessed.json()["state"] == "FAILED"
    assert "Perfil de compressão desconhecido" in reprocessed.json()["error"]
