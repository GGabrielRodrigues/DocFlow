"""BE-21: rotina de retenção de mídias (RN-14, RF-30) e trava de IA em nuvem (RN-15)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.application.retention import MediaRetentionService
from docflow.application.usage import QuotaService
from docflow.core.celery import CELERY_TASK_ROUTES, PURGE_EXPIRED_MEDIA_TASK, create_celery_app
from docflow.core.config import Settings
from docflow.domain.jobs import JobState, JobType
from docflow.domain.usage import UsageMetric
from docflow.infra.database.models import (
    AuditLogModel,
    Base,
    DocumentModel,
    DocumentVersionModel,
    InstitutionModel,
    JobModel,
    MediaModel,
    MediaShareModel,
    SpeakerModel,
    TranscriptEditModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.storage import InMemoryObjectStorage, StorageError
from docflow.main import create_app

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
QUOTAS = QuotaService(Settings(database_url="sqlite://"))
ALPHA = "11111111-1111-4111-8111-111111111111"
BETA = "22222222-2222-4222-8222-222222222222"
ALPHA_USER = "aaaaaaaa-0000-4000-8000-000000000001"
BETA_USER = "bbbbbbbb-0000-4000-8000-000000000001"


@dataclass
class Media:
    id: str
    transcript_id: str


def _factory(tmp_path: Path) -> sessionmaker[Session]:
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'retention.db').as_posix()}")
    factory = create_session_factory(settings)
    Base.metadata.create_all(factory.kw["bind"])
    with factory() as db:
        db.add_all(
            [
                InstitutionModel(
                    id=ALPHA,
                    name="Escola Alfa",
                    institution_type="SCHOOL",
                    cnpj="11222333000181",
                    email="alfa@exemplo.org",
                    retention_days=30,
                ),
                InstitutionModel(
                    id=BETA,
                    name="Escola Beta",
                    institution_type="SCHOOL",
                    cnpj="22333444000192",
                    email="beta@exemplo.org",
                    retention_days=90,
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                UserModel(
                    id=user_id,
                    institution_id=institution_id,
                    name="Usuária",
                    email=f"{user_id}@exemplo.org",
                    password_hash="test",
                    role="ADMIN",
                    status="ACTIVE",
                )
                for user_id, institution_id in ((ALPHA_USER, ALPHA), (BETA_USER, BETA))
            ]
        )
        db.commit()
    return factory


def _add_media(
    factory: sessionmaker[Session],
    storage: InMemoryObjectStorage,
    institution_id: str,
    author_id: str,
    created_at: datetime | None,
) -> Media:
    media_id = str(uuid4())
    transcript_id = str(uuid4())
    speaker_id = str(uuid4())
    key = f"{institution_id}/{media_id}/reuniao.mp4"
    storage.put_object(bucket="media-raw", key=key, body=b"video", content_type="video/mp4")
    storage.put_object(
        bucket="media-processed",
        key=f"{institution_id}/{media_id}/leve.mp4",
        body=b"compressed",
        content_type="video/mp4",
    )
    with factory() as db:
        media = MediaModel(
            id=media_id,
            institution_id=institution_id,
            author_id=author_id,
            original_filename="reuniao.mp4",
            content_type="video/mp4",
            size_bytes=5,
            declared_duration_seconds=60,
            storage_bucket="media-raw",
            storage_key=key,
            multipart_upload_id="upload",
            status="READY",
            has_audio=True,
        )
        if created_at is not None:
            media.created_at = created_at
        db.add(media)
        db.flush()
        db.add(MediaShareModel(media_id=media_id, user_id=author_id))
        db.add(TranscriptModel(id=transcript_id, institution_id=institution_id, media_id=media_id))
        db.flush()
        db.add(
            SpeakerModel(
                id=speaker_id,
                institution_id=institution_id,
                transcript_id=transcript_id,
                name="Falante 1",
            )
        )
        db.flush()
        db.add(
            TranscriptSegmentModel(
                institution_id=institution_id,
                transcript_id=transcript_id,
                speaker_id=speaker_id,
                start_ms=0,
                end_ms=1000,
                text="Pauta aprovada.",
            )
        )
        db.add(
            TranscriptEditModel(
                institution_id=institution_id,
                transcript_id=transcript_id,
                editor_id=author_id,
                version=1,
                action="segment_updated",
                details={},
            )
        )
        QUOTAS.record_media_stored(db, institution_id, media_id, 5)
        db.commit()
    return Media(id=media_id, transcript_id=transcript_id)


def _add_approved_document(
    factory: sessionmaker[Session], institution_id: str, author_id: str
) -> str:
    document_id = str(uuid4())
    with factory() as db:
        db.add(
            DocumentModel(
                id=document_id,
                institution_id=institution_id,
                author_id=author_id,
                title="Ata aprovada",
                status="APPROVED",
                current_version_number=1,
            )
        )
        db.flush()
        db.add(
            DocumentVersionModel(
                institution_id=institution_id,
                document_id=document_id,
                editor_id=author_id,
                version_number=1,
                title="Ata aprovada",
                sections={"pauta": "Pauta aprovada."},
                extracted_fields={},
                status="APPROVED",
                change_type="CREATED",
            )
        )
        db.commit()
    return document_id


def _count(factory: sessionmaker[Session], model: type[Base], **filters: str) -> int:
    with factory() as db:
        statement = select(func.count()).select_from(model)
        for column, value in filters.items():
            statement = statement.where(getattr(model, column) == value)
        return int(db.scalar(statement) or 0)


def _service(
    factory: sessionmaker[Session], storage: InMemoryObjectStorage
) -> MediaRetentionService:
    return MediaRetentionService(
        factory, storage, QUOTAS, extra_buckets=("media-processed",), clock=lambda: NOW
    )


def test_purges_expired_media_and_derived_data_keeping_approved_documents(
    tmp_path: Path,
) -> None:
    factory = _factory(tmp_path)
    storage = InMemoryObjectStorage()
    expired = _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=31))
    recent = _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=29))
    document_id = _add_approved_document(factory, ALPHA, ALPHA_USER)

    report = _service(factory, storage).purge_expired_media()

    assert report.purged_media_ids == [expired.id]
    assert report.failed_media_ids == []
    assert _count(factory, MediaModel, id=expired.id) == 0
    assert _count(factory, TranscriptModel, media_id=expired.id) == 0
    for model in (SpeakerModel, TranscriptSegmentModel, TranscriptEditModel):
        assert _count(factory, model, transcript_id=expired.transcript_id) == 0
        assert _count(factory, model, transcript_id=recent.transcript_id) == 1
    assert _count(factory, MediaShareModel, media_id=expired.id) == 0
    assert not [key for _, key in storage.objects if expired.id in key]
    assert [bucket for bucket, key in storage.objects if recent.id in key] == [
        "media-raw",
        "media-processed",
    ]
    # BE-20: o armazenamento da mídia expirada volta ao saldo da cota.
    with factory() as db:
        assert QUOTAS.used(db, ALPHA, UsageMetric.STORAGE_BYTES) == 5
    # RN-14: documentos aprovados e suas versões permanecem.
    assert _count(factory, DocumentModel, id=document_id) == 1
    assert _count(factory, DocumentVersionModel, document_id=document_id) == 1
    with factory() as db:
        event = db.scalar(select(AuditLogModel).where(AuditLogModel.action == "media.expired"))
        assert event is not None
        assert event.institution_id == ALPHA
        assert event.user_id is None
        assert event.resource_type == "media"
        assert event.resource_id == expired.id
        assert event.details == {
            "reason": "retention_policy",
            "retention_days": 30,
            "transcripts_removed": 1,
        }


def test_compressed_copies_expire_like_any_media(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    storage = InMemoryObjectStorage()
    original = _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=40))
    old_copy = _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=35))
    new_copy = _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=5))
    with factory() as db:
        for copy in (old_copy, new_copy):
            media = db.get(MediaModel, copy.id)
            assert media is not None
            media.source_media_id = original.id
        db.commit()

    report = _service(factory, storage).purge_expired_media()

    assert sorted(report.purged_media_ids) == sorted([original.id, old_copy.id])
    with factory() as db:
        kept = db.get(MediaModel, new_copy.id)
        assert kept is not None
        # A cópia recente fica, só sem o vínculo com a original expirada.
        assert kept.source_media_id is None
    assert [key for _, key in storage.objects if new_copy.id in key]


def test_retention_respects_each_institution_policy(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    storage = InMemoryObjectStorage()
    alpha = _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=45))
    beta = _add_media(factory, storage, BETA, BETA_USER, NOW - timedelta(days=45))

    report = _service(factory, storage).purge_expired_media()

    assert report.institutions_scanned == 2
    assert report.purged_media_ids == [alpha.id]
    assert _count(factory, MediaModel, id=beta.id) == 1
    assert _count(factory, TranscriptModel, media_id=beta.id) == 1


def test_retention_can_be_restricted_to_one_institution(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    storage = InMemoryObjectStorage()
    alpha = _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=400))
    beta = _add_media(factory, storage, BETA, BETA_USER, NOW - timedelta(days=400))

    report = _service(factory, storage).purge_expired_media(BETA)

    assert report.purged_media_ids == [beta.id]
    assert _count(factory, MediaModel, id=alpha.id) == 1


def test_retention_is_idempotent_and_keeps_fresh_media(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    storage = InMemoryObjectStorage()
    expired = _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=60))
    # Mídia criada agora pelo default do modelo (relógio real, depois de NOW).
    fresh = _add_media(factory, storage, ALPHA, ALPHA_USER, None)
    service = _service(factory, storage)

    first = service.purge_expired_media()
    second = service.purge_expired_media()

    assert first.purged_media_ids == [expired.id]
    assert second.purged_media_ids == []
    assert _count(factory, MediaModel, id=fresh.id) == 1
    assert _count(factory, AuditLogModel, action="media.expired") == 1


def test_storage_failure_keeps_records_for_the_next_run(tmp_path: Path) -> None:
    factory = _factory(tmp_path)

    class FlakyStorage(InMemoryObjectStorage):
        fail = True

        def delete_prefix(self, *, bucket: str, prefix: str) -> int:
            if self.fail and bucket == "media-processed":
                raise StorageError("Silo indisponível")
            return InMemoryObjectStorage.delete_prefix(self, bucket=bucket, prefix=prefix)

    storage = FlakyStorage()
    expired = _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=31))
    service = _service(factory, storage)

    failed = service.purge_expired_media()

    assert failed.purged_media_ids == []
    assert failed.failed_media_ids == [expired.id]
    assert _count(factory, MediaModel, id=expired.id) == 1
    assert _count(factory, TranscriptModel, media_id=expired.id) == 1
    assert _count(factory, AuditLogModel, action="media.expired") == 0

    storage.fail = False
    retried = service.purge_expired_media()

    assert retried.purged_media_ids == [expired.id]
    assert _count(factory, MediaModel, id=expired.id) == 0
    assert not [key for _, key in storage.objects if expired.id in key]


def test_audit_log_is_never_purged(tmp_path: Path) -> None:
    factory = _factory(tmp_path)
    storage = InMemoryObjectStorage()
    with factory() as db:
        old_event = AuditLogModel(
            institution_id=ALPHA,
            user_id=ALPHA_USER,
            action="media.uploaded",
            resource_type="media",
            resource_id=str(uuid4()),
            details={},
            created_at=NOW - timedelta(days=3000),
        )
        db.add(old_event)
        db.commit()
        old_event_id = old_event.id
    _add_media(factory, storage, ALPHA, ALPHA_USER, NOW - timedelta(days=31))

    _service(factory, storage).purge_expired_media()

    assert _count(factory, AuditLogModel, id=old_event_id) == 1


def test_purge_task_is_registered_on_io_queue_and_runs(tmp_path: Path, monkeypatch) -> None:
    import docflow.tasks.retention as retention_task

    factory = _factory(tmp_path)
    storage = InMemoryObjectStorage()
    expired = _add_media(factory, storage, ALPHA, ALPHA_USER, datetime(2020, 1, 1, tzinfo=UTC))
    monkeypatch.setattr(retention_task, "S3ObjectStorage", lambda **_: storage)
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'retention.db').as_posix()}",
        celery_task_always_eager=True,
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        storage_endpoint="https://storage.example.test",
        storage_access_key="key",
        storage_secret_key="secret",
    )
    celery_app = create_celery_app(settings)

    assert PURGE_EXPIRED_MEDIA_TASK == "docflow.tasks.io.purge_expired_media"
    assert PURGE_EXPIRED_MEDIA_TASK in celery_app.tasks
    assert CELERY_TASK_ROUTES["docflow.tasks.io.*"] == {"queue": "io"}
    result = celery_app.tasks[PURGE_EXPIRED_MEDIA_TASK].apply().get()

    assert result["status"] == "completed"
    assert result["purged_media"] == 1
    assert result["failed_media"] == 0
    assert _count(factory, MediaModel, id=expired.id) == 0


def test_purge_task_requires_storage(tmp_path: Path) -> None:
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'retention.db').as_posix()}",
        celery_task_always_eager=True,
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        storage_endpoint=None,
    )
    task = create_celery_app(settings).tasks[PURGE_EXPIRED_MEDIA_TASK]

    with pytest.raises(RuntimeError, match="Storage S3"):
        task.run()


# --- RN-15: trava de IA em nuvem -----------------------------------------------------------


def _ai_settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{(tmp_path / 'retention.db').as_posix()}",
        celery_task_always_eager=True,
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        storage_endpoint="https://storage.example.test",
        storage_access_key="key",
        storage_secret_key="secret",
        transcription_provider="fake",
    )


def _client_as(tmp_path: Path, user_id: str) -> tuple[TestClient, sessionmaker[Session]]:
    factory = _factory(tmp_path)
    settings = _ai_settings(tmp_path)
    app = create_app(
        settings, storage=InMemoryObjectStorage(), celery_app=create_celery_app(settings)
    )
    with factory() as db:
        user = db.get(UserModel, user_id)
        assert user is not None
        db.expunge(user)
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app), factory


def test_transcription_request_is_refused_without_ai_consent(tmp_path: Path) -> None:
    client, factory = _client_as(tmp_path, ALPHA_USER)
    media = _add_media(factory, InMemoryObjectStorage(), ALPHA, ALPHA_USER, None)

    response = client.post(f"/api/v1/media/{media.id}/transcribe", json={})
    job_response = client.post("/api/v1/jobs", json={"type": "TRANSCRIPTION", "media_id": media.id})

    for refused in (response, job_response):
        assert refused.status_code == 403
        assert "RN-15" in refused.json()["detail"]
    assert _count(factory, JobModel) == 0


def test_job_reprocess_is_refused_after_consent_is_revoked(tmp_path: Path) -> None:
    client, factory = _client_as(tmp_path, ALPHA_USER)
    media = _add_media(factory, InMemoryObjectStorage(), ALPHA, ALPHA_USER, None)
    job_id = str(uuid4())
    with factory() as db:
        db.add(
            JobModel(
                id=job_id,
                institution_id=ALPHA,
                requested_by_id=ALPHA_USER,
                type=JobType.TRANSCRIPTION.value,
                state=JobState.FAILED.value,
                resource_type="MEDIA",
                resource_id=media.id,
            )
        )
        db.commit()

    response = client.post(f"/api/v1/jobs/{job_id}/reprocess")

    assert response.status_code == 403
    with factory() as db:
        job = db.get(JobModel, job_id)
        assert job is not None
        assert job.state == JobState.FAILED.value


def test_worker_does_not_call_provider_when_consent_was_revoked(
    tmp_path: Path, monkeypatch
) -> None:
    import docflow.tasks.jobs as jobs_task

    factory = _factory(tmp_path)
    media = _add_media(factory, InMemoryObjectStorage(), ALPHA, ALPHA_USER, None)
    job_id = str(uuid4())
    with factory() as db:
        db.add(
            JobModel(
                id=job_id,
                institution_id=ALPHA,
                requested_by_id=ALPHA_USER,
                type=JobType.TRANSCRIPTION.value,
                state=JobState.QUEUED.value,
                resource_type="MEDIA",
                resource_id=media.id,
            )
        )
        db.commit()

    def provider_must_not_run(*args, **kwargs):
        raise AssertionError("o provedor externo não pode ser chamado sem consentimento")

    monkeypatch.setattr(jobs_task, "create_transcription_provider", provider_must_not_run)
    monkeypatch.setattr(jobs_task, "S3ObjectStorage", provider_must_not_run)
    monkeypatch.setattr(jobs_task, "_notify_job_result", lambda *args, **kwargs: None)
    celery_app = create_celery_app(_ai_settings(tmp_path))

    result = celery_app.tasks["docflow.tasks.jobs.run"].apply(args=[job_id, ALPHA]).get()

    assert result["status"] == "failed"
    with factory() as db:
        job = db.get(JobModel, job_id)
        assert job is not None
        assert job.state == JobState.FAILED.value
        assert job.error is not None and "RN-15" in job.error
