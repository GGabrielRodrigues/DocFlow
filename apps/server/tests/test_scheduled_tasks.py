from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from docflow.core.celery import (
    CELERY_BEAT_SCHEDULE,
    CLEANUP_ABANDONED_UPLOADS_TASK,
    CLEANUP_TEMP_FILES_TASK,
    CONSOLIDATE_USAGE_TASK,
    PURGE_EXPIRED_MEDIA_TASK,
    create_celery_app,
)
from docflow.core.config import Settings
from docflow.tasks.scheduled import cleanup_temp_files


def test_celery_beat_schedule_registers_all_wk11_periodic_tasks() -> None:
    app = create_celery_app(Settings())

    expected_tasks = {
        PURGE_EXPIRED_MEDIA_TASK,
        CLEANUP_ABANDONED_UPLOADS_TASK,
        CLEANUP_TEMP_FILES_TASK,
        CONSOLIDATE_USAGE_TASK,
    }
    scheduled_tasks = {entry["task"] for entry in CELERY_BEAT_SCHEDULE.values()}
    assert scheduled_tasks == expected_tasks

    for task_name in expected_tasks:
        assert task_name in app.tasks

    for entry in CELERY_BEAT_SCHEDULE.values():
        assert entry["options"]["queue"] == "io"

    assert app.conf.beat_schedule == CELERY_BEAT_SCHEDULE


def test_cleanup_temp_files_removes_only_stale_docflow_entries(tmp_path: Path) -> None:
    now = 1_700_000_000.0
    old_mtime = now - (30 * 3600)
    fresh_mtime = now - (2 * 3600)

    stale_dir = tmp_path / "docflow-export-old"
    stale_dir.mkdir()
    stale_file = stale_dir / "document.pdf"
    stale_file.write_bytes(b"1234567890")
    os.utime(stale_file, (old_mtime, old_mtime))
    os.utime(stale_dir, (old_mtime, old_mtime))

    fresh_dir = tmp_path / "docflow-compress-fresh"
    fresh_dir.mkdir()
    (fresh_dir / "video.mp4").write_bytes(b"abc")
    os.utime(fresh_dir, (fresh_mtime, fresh_mtime))

    unrelated_dir = tmp_path / "other-app-old"
    unrelated_dir.mkdir()
    os.utime(unrelated_dir, (old_mtime, old_mtime))

    report = cleanup_temp_files(tmp_path, max_age_hours=24, now_timestamp=now)

    assert report["removed_entries"] == 1
    assert report["reclaimed_bytes"] == 10
    assert report["errors"] == 0
    assert not stale_dir.exists()
    assert fresh_dir.exists()
    assert unrelated_dir.exists()


def test_cleanup_temp_files_rejects_negative_age(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="negativo"):
        cleanup_temp_files(tmp_path, max_age_hours=-1)


def test_cleanup_temp_files_task_executes_eager(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_report = {"removed_entries": 2, "reclaimed_bytes": 512, "errors": 0}
    monkeypatch.setattr(
        "docflow.tasks.scheduled.cleanup_temp_files",
        MagicMock(return_value=fake_report),
    )
    app = create_celery_app(Settings(celery_task_always_eager=True))
    result = app.tasks[CLEANUP_TEMP_FILES_TASK].apply(kwargs={"max_age_hours": 12}).get()
    assert result == {"status": "completed", **fake_report}


def test_cleanup_abandoned_uploads_task_marks_stuck_media_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace
    from uuid import uuid4

    expired_id = uuid4()
    stuck_media = SimpleNamespace(
        id=str(expired_id),
        status="UPLOADING",
        validation_error=None,
    )
    fake_db = MagicMock()
    fake_db.__enter__.return_value = fake_db
    fake_db.scalars.return_value.all.return_value = [stuck_media]

    monkeypatch.setattr(
        "docflow.tasks.scheduled.create_session_factory",
        MagicMock(return_value=lambda: fake_db),
    )
    monkeypatch.setattr(
        "docflow.tasks.scheduled.MediaUploadService.cleanup_expired_sessions",
        MagicMock(return_value=[expired_id]),
    )

    app = create_celery_app(Settings(celery_task_always_eager=True))
    result = app.tasks[CLEANUP_ABANDONED_UPLOADS_TASK].apply().get()

    assert result == {
        "status": "completed",
        "expired_sessions_cleaned": 1,
        "media_marked_failed": 1,
    }
    assert stuck_media.status == "FAILED"
    assert stuck_media.validation_error == "Upload expirado e limpo automaticamente"
    fake_db.commit.assert_called_once()


def test_consolidate_usage_task_reconciles_storage_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_db = MagicMock()
    fake_db.__enter__.return_value = fake_db
    fake_db.scalars.return_value.all.return_value = ["inst-1", "inst-2"]
    # inst-1: actual 5000 vs recorded 3000 (drift +2000)
    # inst-2: actual 1000 vs recorded 1000 (drift 0)
    fake_db.scalar.side_effect = [5000, 1000]

    monkeypatch.setattr(
        "docflow.tasks.scheduled.create_session_factory",
        MagicMock(return_value=lambda: fake_db),
    )
    monkeypatch.setattr(
        "docflow.tasks.scheduled.QuotaService.used",
        MagicMock(side_effect=[3000, 1000]),
    )

    app = create_celery_app(Settings(celery_task_always_eager=True))
    result = app.tasks[CONSOLIDATE_USAGE_TASK].apply().get()

    assert result == {
        "status": "completed",
        "institutions_checked": 2,
        "adjustments_created": 1,
        "total_drift_bytes": 2000,
        "alerts_sent": 0,
    }
    assert fake_db.add.call_count == 1
    assert fake_db.commit.call_count == 1
