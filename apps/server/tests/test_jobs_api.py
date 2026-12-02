import asyncio
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from docflow.api.routers.auth import get_current_user
from docflow.core.celery import create_celery_app
from docflow.core.config import Settings
from docflow.domain.jobs import InvalidJobTransitionError, Job, JobState, JobType
from docflow.infra.database.models import (
    Base,
    InstitutionModel,
    JobModel,
    MediaModel,
    SpeakerModel,
    TranscriptModel,
    TranscriptSegmentModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.storage import InMemoryObjectStorage
from docflow.infra.transcription import FakeTranscriptionProvider
from docflow.main import create_app
from docflow.tasks.jobs import _transcribe_with_cancellation


def _pipeline_settings(database_url: str) -> Settings:
    return Settings(
        database_url=database_url,
        celery_task_always_eager=True,
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        storage_endpoint="https://storage.example.test",
        storage_access_key="test-access-key",
        storage_secret_key="test-secret-key",
        transcription_provider="fake",
    )


def _add_consenting_institution(factory, institution_id: str) -> None:
    """Instituição com IA em nuvem habilitada: a transcrição exige o consentimento (RN-15)."""
    with factory() as db:
        db.add(
            InstitutionModel(
                id=institution_id,
                name="Instituição",
                institution_type="SCHOOL",
                cnpj=f"{abs(hash(institution_id)) % 10**14:014d}",
                email="instituicao@example.com",
                ai_processing_enabled=True,
            )
        )
        db.commit()


def _patch_job_pipeline(monkeypatch, tmp_path: Path) -> list[FakeTranscriptionProvider]:
    import docflow.tasks.jobs as jobs_task

    providers: list[FakeTranscriptionProvider] = []

    class FakeStorage:
        def __init__(self, **kwargs) -> None:
            pass

        def presign_object(
            self,
            *,
            bucket: str,
            key: str,
            expires_seconds: int = 900,
        ) -> str:
            return f"https://storage.example.test/{bucket}/{key}"

    @contextmanager
    def normalize(self, media_url: str, *, is_canceled):
        audio_path = tmp_path / f"{uuid4()}.flac"
        audio_path.write_bytes(b"normalized audio")
        try:
            yield audio_path
        finally:
            audio_path.unlink(missing_ok=True)

    def create_provider(settings: Settings) -> FakeTranscriptionProvider:
        provider = FakeTranscriptionProvider()
        providers.append(provider)
        return provider

    monkeypatch.setattr(jobs_task, "S3ObjectStorage", FakeStorage)
    monkeypatch.setattr(jobs_task.FFmpegAudioNormalizer, "normalize", normalize)
    monkeypatch.setattr(jobs_task, "create_transcription_provider", create_provider)
    return providers


def test_job_state_machine_transitions() -> None:
    job = Job(
        id=uuid4(),
        institution_id=uuid4(),
        requested_by_id=uuid4(),
        type=JobType.TRANSCRIPTION,
        state=JobState.QUEUED,
        progress=0,
        error=None,
        attempts=1,
        resource_type="MEDIA",
        resource_id=uuid4(),
        idempotency_key="job-1",
        celery_task_id=None,
    )

    processing = job.transition(JobState.PROCESSING)
    completed = processing.transition(JobState.COMPLETED)
    assert completed.state == JobState.COMPLETED
    failed = processing.transition(JobState.FAILED)
    requeued = failed.transition(JobState.QUEUED)
    assert requeued.state == JobState.QUEUED

    try:
        completed.transition(JobState.PROCESSING)
    except InvalidJobTransitionError:
        pass
    else:
        raise AssertionError("Job concluído não pode voltar para processamento")


def test_transcription_provider_is_canceled_when_job_is_canceled() -> None:
    class WaitingProvider:
        canceled = False

        async def transcribe(
            self,
            audio_path: str,
            *,
            language: str = "pt-BR",
            expected_speakers: int | None = None,
        ):
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                self.canceled = True
                raise

    provider = WaitingProvider()
    result = asyncio.run(
        _transcribe_with_cancellation(
            provider,
            "audio.flac",
            language="pt-BR",
            expected_speakers=None,
            is_canceled=lambda: True,
        )
    )

    assert result is None
    assert provider.canceled


def test_job_create_status_idempotency_and_sse(tmp_path, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    providers = _patch_job_pipeline(monkeypatch, tmp_path)
    institution_id = str(uuid4())
    author = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Autor",
        email="autor@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    database_path = tmp_path / "jobs.db"
    settings = _pipeline_settings(f"sqlite:///{database_path}")
    celery_app = create_celery_app(settings)
    app = create_app(settings, storage=InMemoryObjectStorage(), celery_app=celery_app)
    app.dependency_overrides[get_current_user] = lambda: author
    _add_consenting_institution(create_session_factory(settings), institution_id)
    client = TestClient(app)

    init = client.post(
        "/api/v1/media/uploads/init",
        json={
            "filename": "reuniao.mp4",
            "content_type": "video/mp4",
            "size_bytes": 60_000_000,
            "duration_seconds": 120,
        },
    )
    assert init.status_code == 201
    media_id = init.json()["media_id"]
    factory = create_session_factory(settings)
    with factory() as db:
        media = db.get(MediaModel, media_id)
        assert media is not None
        media.status = "READY"
        media.has_audio = True
        db.commit()

    created = client.post(
        "/api/v1/jobs",
        headers={"Idempotency-Key": "same-request"},
        json={"type": "TRANSCRIPTION", "media_id": media_id},
    )
    assert created.status_code == 202
    job = created.json()
    assert job["state"] == "COMPLETED"
    assert job["progress"] == 100
    assert job["attempts"] == 1
    assert providers[0].calls[0][1:] == ("pt-BR", None)
    assert not Path(providers[0].calls[0][0]).exists()
    with factory() as db:
        transcript = db.query(TranscriptModel).filter_by(media_id=media_id).one()
        assert transcript.language == "pt-BR"
        assert len(db.query(SpeakerModel).filter_by(transcript_id=transcript.id).all()) == 2
        segments = (
            db.query(TranscriptSegmentModel)
            .filter_by(transcript_id=transcript.id)
            .order_by(TranscriptSegmentModel.start_ms)
            .all()
        )
        assert [segment.text for segment in segments] == [
            "A reunião foi iniciada.",
            "A pauta foi aprovada.",
        ]

    repeated = client.post(
        "/api/v1/jobs",
        headers={"Idempotency-Key": "same-request"},
        json={"type": "TRANSCRIPTION", "media_id": media_id},
    )
    assert repeated.status_code == 202
    assert repeated.json()["id"] == job["id"]

    status_response = client.get(f"/api/v1/jobs/{job['id']}")
    assert status_response.status_code == 200
    assert status_response.json()["state"] == "COMPLETED"

    events = client.get(f"/api/v1/jobs/{job['id']}/events")
    assert events.status_code == 200
    assert "COMPLETED" in events.text


def test_job_cancel_list_and_reprocess(tmp_path: Path, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    _patch_job_pipeline(monkeypatch, tmp_path)
    institution_id = str(uuid4())
    user = UserModel(
        id=str(uuid4()),
        institution_id=institution_id,
        name="Autor",
        email="autor@example.com",
        password_hash="test",
        role="EMPLOYEE",
        status="ACTIVE",
    )
    job_id = str(uuid4())
    settings = _pipeline_settings(f"sqlite:///{tmp_path / 'cancel.db'}")
    celery_app = create_celery_app(settings)
    app = create_app(settings, storage=InMemoryObjectStorage(), celery_app=celery_app)
    app.dependency_overrides[get_current_user] = lambda: user
    factory = create_session_factory(settings)
    Base.metadata.create_all(factory.kw["bind"])
    _add_consenting_institution(factory, institution_id)
    media_id = str(uuid4())
    with factory() as db:
        db.add(
            MediaModel(
                id=media_id,
                institution_id=institution_id,
                author_id=user.id,
                original_filename="reuniao.mp4",
                content_type="video/mp4",
                size_bytes=100,
                declared_duration_seconds=10,
                storage_bucket="media-raw",
                storage_key=f"{institution_id}/{media_id}/reuniao.mp4",
                multipart_upload_id="upload-id",
                status="READY",
                has_audio=True,
            )
        )
        db.add(
            JobModel(
                id=job_id,
                institution_id=institution_id,
                requested_by_id=user.id,
                type=JobType.TRANSCRIPTION.value,
                state=JobState.QUEUED.value,
                progress=0,
                error=None,
                attempts=1,
                resource_type="MEDIA",
                resource_id=media_id,
            )
        )
        db.commit()

    client = TestClient(app)
    canceled = client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert canceled.status_code == 200
    assert canceled.json()["state"] == "CANCELED"

    reprocessed = client.post(f"/api/v1/jobs/{job_id}/retry")
    assert reprocessed.status_code == 200
    assert reprocessed.json()["state"] == "COMPLETED"

    listing = client.get("/api/v1/jobs")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1


def test_job_worker_persists_failed_state_after_retries(
    tmp_path: Path,
    monkeypatch,
) -> None:
    institution_id = str(uuid4())
    job_id = str(uuid4())
    _patch_job_pipeline(monkeypatch, tmp_path)
    settings = _pipeline_settings(f"sqlite:///{tmp_path / 'failure.db'}")
    celery_app = create_celery_app(settings)
    factory = create_session_factory(settings)
    Base.metadata.create_all(factory.kw["bind"])
    _add_consenting_institution(factory, institution_id)
    media_id = str(uuid4())
    with factory() as db:
        db.add(
            MediaModel(
                id=media_id,
                institution_id=institution_id,
                author_id=None,
                original_filename="reuniao.mp4",
                content_type="video/mp4",
                size_bytes=100,
                declared_duration_seconds=10,
                storage_bucket="media-raw",
                storage_key=f"{institution_id}/{media_id}/reuniao.mp4",
                multipart_upload_id="upload-id",
                status="READY",
                has_audio=True,
            )
        )
        db.add(
            JobModel(
                id=job_id,
                institution_id=institution_id,
                requested_by_id=str(uuid4()),
                type=JobType.TRANSCRIPTION.value,
                state=JobState.QUEUED.value,
                progress=0,
                error=None,
                attempts=1,
                resource_type="MEDIA",
                resource_id=media_id,
            )
        )
        db.commit()

    import docflow.tasks.jobs as jobs_task

    def fail_provider(*args, **kwargs):
        raise RuntimeError("provedor indisponível")

    monkeypatch.setattr(jobs_task, "create_transcription_provider", fail_provider)
    monkeypatch.setattr(jobs_task, "_notify_job_result", lambda *args, **kwargs: None)

    task = celery_app.tasks["docflow.tasks.jobs.run"]
    task.push_request(retries=3, id="failure-test", is_eager=True)
    try:
        task.run(job_id, institution_id)
    finally:
        task.pop_request()

    with factory() as db:
        job = db.get(JobModel, job_id)
        assert job is not None
        assert job.state == JobState.FAILED.value
        assert job.error == "provedor indisponível"
