from __future__ import annotations

import json
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

from docflow.core.celery import create_celery_app
from docflow.core.config import Settings
from docflow.domain.media import (
    MAX_DURATION_SECONDS,
    MediaMetadata,
    MediaValidationError,
    validate_media_metadata,
)
from docflow.infra.database.models import Base, MediaModel
from docflow.infra.database.session import create_session_factory
from docflow.infra.media_probe import FFprobeMetadataExtractor


def test_ffprobe_extracts_duration_codecs_and_video_dimensions(monkeypatch) -> None:
    probe_output = {
        "format": {"duration": "99.5"},
        "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080},
            {"codec_type": "audio", "codec_name": "aac"},
        ],
    }
    calls: list[dict[str, object]] = []

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append({"command": command, **kwargs})
        return subprocess.CompletedProcess(command, 0, json.dumps(probe_output), "")

    monkeypatch.setattr(subprocess, "run", run)

    metadata = FFprobeMetadataExtractor().extract("https://storage.invalid/signed-media")

    assert metadata == MediaMetadata(99.5, True, "aac", "h264", 1920, 1080)
    assert calls[0]["command"][-1] == "https://storage.invalid/signed-media"
    assert calls[0]["timeout"] == 120


@pytest.mark.parametrize(
    "returncode, stdout",
    [(1, ""), (0, "not-json"), (0, '{"streams":[]}')],
)
def test_ffprobe_rejects_corrupted_or_unreadable_media(
    monkeypatch,
    returncode: int,
    stdout: str,
) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, returncode, stdout, "error"),
    )

    with pytest.raises(MediaValidationError, match="corrompido"):
        FFprobeMetadataExtractor().extract("https://storage.invalid/signed-media")


def test_media_validation_rejects_missing_audio_and_actual_duration_over_limit() -> None:
    no_audio = MediaMetadata(60, False, None, "h264", 1280, 720)
    over_limit = MediaMetadata(MAX_DURATION_SECONDS + 0.01, True, "aac", None, None, None)

    with pytest.raises(MediaValidationError, match="faixa de áudio"):
        validate_media_metadata(no_audio)
    with pytest.raises(MediaValidationError, match="2h30"):
        validate_media_metadata(over_limit)


class _FakeStorage:
    def __init__(self) -> None:
        self.deleted: list[tuple[str, str]] = []

    def presign_object(self, *, bucket: str, key: str) -> str:
        return f"https://storage.invalid/{bucket}/{key}"

    def delete_object(self, *, bucket: str, key: str) -> None:
        self.deleted.append((bucket, key))


def _run_validation_task(
    tmp_path: Path,
    monkeypatch,
    metadata: MediaMetadata | None,
) -> tuple[dict[str, object], MediaModel, _FakeStorage]:
    import docflow.tasks.media as media_task

    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'media.db'}",
        storage_endpoint="https://storage.invalid",
        storage_access_key="test-access",
        storage_secret_key="test-secret",
    )
    celery_app = create_celery_app(settings)
    session_factory = create_session_factory(settings)
    Base.metadata.create_all(session_factory.kw["bind"])
    media_id = str(uuid4())
    with session_factory() as db:
        db.add(
            MediaModel(
                id=media_id,
                institution_id=str(uuid4()),
                original_filename="meeting.mp4",
                content_type="video/mp4",
                size_bytes=1024,
                declared_duration_seconds=60,
                storage_bucket="media-raw",
                storage_key=f"{media_id}/meeting.mp4",
                multipart_upload_id="upload-id",
                status="PROCESSING",
            )
        )
        db.commit()

    storage = _FakeStorage()
    monkeypatch.setattr(media_task, "S3ObjectStorage", lambda **kwargs: storage)

    class _FakeExtractor:
        def __init__(self, *args: object) -> None:
            pass

        def extract(self, media_url: str) -> MediaMetadata:
            assert media_url.startswith("https://storage.invalid/")
            if metadata is None:
                raise MediaValidationError("O arquivo está corrompido ou não é uma mídia válida")
            return metadata

    monkeypatch.setattr(media_task, "FFprobeMetadataExtractor", _FakeExtractor)
    task = celery_app.tasks["docflow.tasks.io.validate_media"]
    task.push_request(retries=0, id="media-validation-test")
    try:
        result = task.run(media_id)
    finally:
        task.pop_request()

    with session_factory() as db:
        saved = db.get(MediaModel, media_id)
        assert saved is not None
        db.expunge(saved)
    return result, saved, storage


def test_media_validation_task_persists_metadata_and_marks_ready(tmp_path, monkeypatch) -> None:
    metadata = MediaMetadata(92.25, True, "aac", "h264", 1920, 1080)

    result, saved, storage = _run_validation_task(tmp_path, monkeypatch, metadata)

    assert result == {"media_id": saved.id, "status": "READY"}
    assert saved.status == "READY"
    assert saved.duration_seconds == 92.25
    assert saved.audio_codec == "aac"
    assert saved.video_codec == "h264"
    assert (saved.width, saved.height, saved.has_audio) == (1920, 1080, True)
    assert saved.validation_error is None
    assert storage.deleted == []


def test_media_validation_task_rejects_corrupted_media_and_removes_object(
    tmp_path,
    monkeypatch,
) -> None:
    result, saved, storage = _run_validation_task(tmp_path, monkeypatch, None)

    assert result["status"] == "FAILED"
    assert saved.status == "FAILED"
    assert saved.validation_error is not None
    assert "corrompido" in saved.validation_error
    assert storage.deleted == [("media-raw", f"{saved.id}/meeting.mp4")]
