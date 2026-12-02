"""BE-20: registro de consumo, cotas por instituição, bloqueio e aviso ao administrador."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.application.usage import QuotaService
from docflow.core.celery import create_celery_app
from docflow.core.config import Settings
from docflow.domain.usage import (
    GIB,
    QuotaExceededError,
    UsageMetric,
    UsagePeriod,
    crossed_thresholds,
    format_quantity,
)
from docflow.infra.database.models import (
    InstitutionModel,
    JobModel,
    MediaModel,
    QuotaAlertModel,
    TemplateModel,
    TranscriptModel,
    UsageRecordModel,
    UserModel,
)
from docflow.infra.database.session import create_session_factory
from docflow.infra.email.memory import InMemoryEmailSender
from docflow.infra.email.renderer import EmailTemplateRenderer
from docflow.infra.storage import InMemoryObjectStorage
from docflow.infra.transcription import FakeTranscriptionProvider
from docflow.main import create_app

INSTITUTION = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"
ADMIN = "aaaaaaaa-0000-4000-8000-000000000001"
EMPLOYEE = "aaaaaaaa-0000-4000-8000-000000000002"
INACTIVE_ADMIN = "aaaaaaaa-0000-4000-8000-000000000003"


# Domínio -------------------------------------------------------------------------------


def test_crossed_thresholds_only_reports_new_crossings() -> None:
    assert crossed_thresholds(0, 79, 100) == []
    assert crossed_thresholds(79, 80, 100) == [80]
    assert crossed_thresholds(50, 100, 100) == [80, 100]
    assert crossed_thresholds(80, 99, 100) == []
    assert crossed_thresholds(100, 150, 100) == []
    assert crossed_thresholds(10, 5, 100) == []
    assert crossed_thresholds(0, 10, 0) == []


def test_usage_period_is_utc_calendar_month() -> None:
    december = UsagePeriod.containing(datetime(2026, 12, 31, 23, 59, tzinfo=UTC))
    assert december.start == datetime(2026, 12, 1, tzinfo=UTC)
    assert december.end == datetime(2027, 1, 1, tzinfo=UTC)
    assert december.key == "2026-12"
    june = UsagePeriod.containing(datetime(2026, 6, 15))
    assert (june.start.month, june.end.month) == (6, 7)


def test_quantities_are_formatted_in_portuguese() -> None:
    assert format_quantity(UsageMetric.TRANSCRIPTION_SECONDS, 90) == "1,5 min"
    assert format_quantity(UsageMetric.LLM_TOKENS, 1_234_567) == "1.234.567 tokens"
    assert format_quantity(UsageMetric.STORAGE_BYTES, GIB * 3 // 2) == "1,50 GB"


def test_quota_exceeded_detail_explains_exhausted_and_insufficient_quota() -> None:
    period = UsagePeriod.containing(datetime(2026, 12, 2, tzinfo=UTC))
    exhausted = QuotaExceededError(
        institution_id=INSTITUTION,
        metric=UsageMetric.TRANSCRIPTION_SECONDS,
        used=600,
        limit=600,
        requested=60,
        period=period,
    )
    assert "esgotada" in exhausted.detail
    assert "01/01/2027" in exhausted.detail
    insufficient = QuotaExceededError(
        institution_id=INSTITUTION,
        metric=UsageMetric.STORAGE_BYTES,
        used=GIB,
        limit=2 * GIB,
        requested=2 * GIB,
        period=None,
    )
    assert "não comporta" in insufficient.detail
    assert "Libere espaço" in insufficient.detail


def test_quota_alert_email_renders_text_and_html() -> None:
    renderer = EmailTemplateRenderer()
    subject, text_body, html_body = renderer.render_quota_alert(
        recipient_name="Ana",
        institution_name="Escola Alfa",
        resource="transcrição",
        used="600,0 min",
        limit="600,0 min",
        percent=100,
        renewal="01/01/2027 (UTC)",
        settings_url="https://app.exemplo.org/institution",
    )
    assert subject == "[Cota esgotada] Transcrição — Escola Alfa — DocFlow"
    assert "foi esgotada" in text_body
    assert "Renovação: 01/01/2027 (UTC)" in text_body
    assert "Ver consumo" in html_body
    assert "01/01/2027" in html_body

    subject, text_body, html_body = renderer.render_quota_alert(
        recipient_name="Ana",
        institution_name="Escola Alfa",
        resource="armazenamento",
        used="80,00 GB",
        limit="100,00 GB",
        percent=80,
    )
    assert subject.startswith("[Cota em 80%]")
    assert "já usou 80%" in text_body
    assert "Renovação" not in text_body
    assert "Ver consumo" not in html_body


# Serviço -------------------------------------------------------------------------------


@pytest.fixture
def factory(tmp_path: Path) -> sessionmaker[Session]:
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'usage.db').as_posix()}")
    create_app(settings)  # cria o schema SQLite
    session_factory = create_session_factory(settings)
    with session_factory() as db:
        db.add_all(
            [
                _institution(INSTITUTION, "Escola Alfa"),
                _institution(OTHER, "Escola Beta", cnpj="22333444000192"),
            ]
        )
        db.flush()
        db.add_all(
            [
                _user(ADMIN, "ADMIN", "ana@alfa.org"),
                _user(EMPLOYEE, "EMPLOYEE", "bruno@alfa.org"),
                _user(INACTIVE_ADMIN, "ADMIN", "carla@alfa.org", status="INACTIVE"),
            ]
        )
        db.commit()
    return session_factory


def _institution(institution_id: str, name: str, cnpj: str = "11222333000181") -> InstitutionModel:
    return InstitutionModel(
        id=institution_id,
        name=name,
        institution_type="SCHOOL",
        cnpj=cnpj,
        email=f"contato@{institution_id[:4]}.org",
        # Transcrição e geração exigem a IA em nuvem habilitada (RN-15, BE-21).
        ai_processing_enabled=True,
    )


def _user(user_id: str, role: str, email: str, status: str = "ACTIVE") -> UserModel:
    return UserModel(
        id=user_id,
        institution_id=INSTITUTION,
        name=email.split("@")[0].capitalize(),
        email=email,
        password_hash="test",
        role=role,
        status=status,
    )


def test_default_limits_and_institution_override(factory: sessionmaker[Session]) -> None:
    service = QuotaService(Settings(quota_transcription_minutes=10, quota_storage_gb=2))
    with factory() as db:
        institution = db.get(InstitutionModel, INSTITUTION)
        assert institution is not None
        limits = service.limits(institution)
        assert limits.transcription_seconds == 600
        assert limits.llm_tokens == 5_000_000
        assert limits.storage_bytes == 2 * GIB
        institution.quota_llm_tokens = 1000
        assert service.limits(institution).llm_tokens == 1000


def test_monthly_usage_resets_and_storage_is_a_balance(factory: sessionmaker[Session]) -> None:
    now = {"value": datetime(2026, 11, 30, 23, 0, tzinfo=UTC)}
    service = QuotaService(Settings(), clock=lambda: now["value"])
    with factory() as db:
        service.record_transcription(db, INSTITUTION, "job-1", 59.2)
        service.record_llm_tokens(
            db, INSTITUTION, input_tokens=700, output_tokens=300, source_type="test"
        )
        service.record_media_stored(db, INSTITUTION, "media-1", 1000)
        service.record_media_stored(db, OTHER, "media-2", 5000)
        db.commit()
        assert service.used(db, INSTITUTION, UsageMetric.TRANSCRIPTION_SECONDS) == 60
        assert service.used(db, INSTITUTION, UsageMetric.LLM_TOKENS) == 1000
        assert service.used(db, INSTITUTION, UsageMetric.STORAGE_BYTES) == 1000

        now["value"] = datetime(2026, 12, 1, 0, 1, tzinfo=UTC)
        assert service.used(db, INSTITUTION, UsageMetric.TRANSCRIPTION_SECONDS) == 0
        assert service.used(db, INSTITUTION, UsageMetric.LLM_TOKENS) == 0
        assert service.used(db, INSTITUTION, UsageMetric.STORAGE_BYTES) == 1000

        service.record_media_released(db, INSTITUTION, "media-1")
        service.record_media_released(db, INSTITUTION, "media-1")
        service.record_media_released(db, INSTITUTION, "never-stored")
        db.commit()
        assert service.used(db, INSTITUTION, UsageMetric.STORAGE_BYTES) == 0
        assert service.used(db, OTHER, UsageMetric.STORAGE_BYTES) == 5000


def test_recording_is_idempotent(factory: sessionmaker[Session]) -> None:
    service = QuotaService(Settings())
    with factory() as db:
        service.record_transcription(db, INSTITUTION, "job-1", 30)
        db.commit()
        assert service.record_transcription(db, INSTITUTION, "job-1", 30) == []
        service.record_media_stored(db, INSTITUTION, "media-1", 10)
        db.commit()
        service.record_media_stored(db, INSTITUTION, "media-1", 10)
        db.commit()
        assert service.used(db, INSTITUTION, UsageMetric.TRANSCRIPTION_SECONDS) == 30
        assert service.used(db, INSTITUTION, UsageMetric.STORAGE_BYTES) == 10
        assert service.record(db, INSTITUTION, UsageMetric.LLM_TOKENS, 0, source_type="x") == []


def test_ensure_available_blocks_exhausted_or_insufficient_quota(
    factory: sessionmaker[Session],
) -> None:
    service = QuotaService(Settings(quota_transcription_minutes=1))
    with factory() as db:
        service.ensure_available(db, INSTITUTION, UsageMetric.TRANSCRIPTION_SECONDS, 60)
        with pytest.raises(QuotaExceededError) as insufficient:
            service.ensure_available(db, INSTITUTION, UsageMetric.TRANSCRIPTION_SECONDS, 61)
        assert insufficient.value.used == 0
        assert insufficient.value.requested == 61
        service.record_transcription(db, INSTITUTION, "job-1", 60)
        db.commit()
        with pytest.raises(QuotaExceededError) as exhausted:
            service.ensure_available(db, INSTITUTION, UsageMetric.TRANSCRIPTION_SECONDS)
        assert exhausted.value.limit == 60
        assert exhausted.value.period is not None
        # Instituição inexistente não é bloqueada aqui (a rota responde 404 antes).
        service.ensure_available(db, str(uuid4()), UsageMetric.LLM_TOKENS)


def test_alerts_are_sent_to_active_admins_once_per_threshold_and_period(
    factory: sessionmaker[Session],
) -> None:
    sender = InMemoryEmailSender()
    service = QuotaService(
        Settings(quota_llm_tokens=1000, web_base_url="https://app.exemplo.org"),
        factory,
        sender,
    )
    with factory() as db:
        first = service.record_llm_tokens(
            db, INSTITUTION, input_tokens=800, output_tokens=0, source_type="test"
        )
        db.commit()
    assert [alert.threshold for alert in first] == [80]
    service.notify(first)
    service.notify(first)
    assert len(sender.sent_messages) == 1
    message = sender.sent_messages[0]
    assert [recipient.email for recipient in message.recipients] == ["ana@alfa.org"]
    assert "Cota em 80%" in message.subject
    assert "800 tokens" in message.body_text
    assert "https://app.exemplo.org/institution" in message.body_text

    with factory() as db:
        second = service.record_llm_tokens(
            db, INSTITUTION, input_tokens=100, output_tokens=200, source_type="test"
        )
        db.commit()
    service.notify(second)
    assert [alert.threshold for alert in second] == [100]
    assert len(sender.sent_messages) == 2
    assert "Cota esgotada" in sender.sent_messages[1].subject
    with factory() as db:
        claims = db.scalars(select(QuotaAlertModel)).all()
        assert sorted(claim.threshold for claim in claims) == [80, 100]


def test_failed_delivery_releases_the_alert_for_a_new_attempt(
    factory: sessionmaker[Session],
) -> None:
    failing = InMemoryEmailSender(should_fail=True)
    service = QuotaService(Settings(quota_llm_tokens=10), factory, failing)
    with factory() as db:
        alerts = service.record_llm_tokens(
            db, INSTITUTION, input_tokens=10, output_tokens=0, source_type="test"
        )
        db.commit()
    service.notify(alerts)
    with factory() as db:
        assert db.scalars(select(QuotaAlertModel)).all() == []

    working = InMemoryEmailSender()
    QuotaService(Settings(quota_llm_tokens=10), factory, working).notify(alerts)
    assert len(working.sent_messages) == 2  # 80% e 100%


# API -----------------------------------------------------------------------------------


@dataclass
class ApiContext:
    client: TestClient
    factory: sessionmaker[Session]
    sender: InMemoryEmailSender
    act_as: Callable[[str], None]
    providers: list[FakeTranscriptionProvider]

    def set_quota(self, **values: Any) -> None:
        with self.factory() as db:
            institution = db.get(InstitutionModel, INSTITUTION)
            assert institution is not None
            for key, value in values.items():
                setattr(institution, key, value)
            db.commit()

    def upload(self, size_bytes: int = 1000, duration_seconds: int = 120) -> str:
        init = self.client.post(
            "/api/v1/media/uploads/init",
            json={
                "filename": "reuniao.mp4",
                "content_type": "video/mp4",
                "size_bytes": size_bytes,
                "duration_seconds": duration_seconds,
            },
        )
        assert init.status_code == 201, init.text
        media_id = str(init.json()["media_id"])
        total_parts = init.json()["total_parts"]
        complete = self.client.post(
            f"/api/v1/media/{media_id}/uploads/complete",
            json={
                "parts": [
                    {"part_number": number, "etag": f"etag-{number}"}
                    for number in range(1, total_parts + 1)
                ]
            },
        )
        assert complete.status_code == 200, complete.text
        with self.factory() as db:
            media = db.get(MediaModel, media_id)
            assert media is not None
            media.status = "READY"
            media.has_audio = True
            db.commit()
        return media_id


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ApiContext:
    import docflow.tasks.jobs as jobs_task

    providers: list[FakeTranscriptionProvider] = []

    class FakeStorage:
        def __init__(self, **kwargs: Any) -> None:
            pass

        def presign_object(self, *, bucket: str, key: str, expires_seconds: int = 900) -> str:
            return f"https://storage.example.test/{bucket}/{key}"

    @contextmanager
    def normalize(self: Any, media_url: str, *, is_canceled: Any) -> Any:
        audio_path = tmp_path / f"{uuid4()}.flac"
        audio_path.write_bytes(b"audio")
        yield audio_path

    def create_provider(settings: Settings) -> FakeTranscriptionProvider:
        provider = FakeTranscriptionProvider()
        providers.append(provider)
        return provider

    sender = InMemoryEmailSender()
    monkeypatch.setattr(jobs_task, "S3ObjectStorage", FakeStorage)
    monkeypatch.setattr(jobs_task.FFmpegAudioNormalizer, "normalize", normalize)
    monkeypatch.setattr(jobs_task, "create_transcription_provider", create_provider)
    monkeypatch.setattr(jobs_task, "_notify_job_result", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        jobs_task,
        "_quota_service",
        lambda settings, session_factory: QuotaService(settings, session_factory, sender),
    )
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'quotas-api.db').as_posix()}",
        celery_task_always_eager=True,
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        storage_endpoint="https://storage.example.test",
        storage_access_key="test-access-key",
        storage_secret_key="test-secret-key",
        transcription_provider="fake",
    )
    app = create_app(
        settings,
        storage=InMemoryObjectStorage(),
        celery_app=create_celery_app(settings),
        email_sender=sender,
    )
    session_factory = create_session_factory(settings)
    with session_factory() as db:
        db.add(_institution(INSTITUTION, "Escola Alfa"))
        db.flush()
        users = [
            _user(ADMIN, "ADMIN", "ana@alfa.org"),
            _user(EMPLOYEE, "EMPLOYEE", "bruno@alfa.org"),
        ]
        db.add_all(users)
        db.commit()
        by_id = {user.id: user for user in users}
        for user in users:
            db.expunge(user)
    current = {"user": by_id[EMPLOYEE]}
    app.dependency_overrides[get_current_user] = lambda: current["user"]

    def act_as(user_id: str) -> None:
        current["user"] = by_id[user_id]

    return ApiContext(TestClient(app), session_factory, sender, act_as, providers)


def test_institution_exposes_usage_and_effective_quotas(api: ApiContext) -> None:
    media_id = api.upload(size_bytes=GIB // 2)
    job = api.client.post("/api/v1/jobs", json={"type": "TRANSCRIPTION", "media_id": media_id})
    assert job.status_code == 202
    assert job.json()["state"] == "COMPLETED"
    api.set_quota(quota_storage_bytes=GIB)

    response = api.client.get("/api/v1/institution")

    assert response.status_code == 200
    usage = response.json()["usage"]
    period = UsagePeriod.containing(datetime.now(UTC))
    assert usage["period_start"].startswith(period.start.strftime("%Y-%m-%d"))
    assert usage["period_end"].startswith(period.end.strftime("%Y-%m-%d"))
    # O provedor fake devolve 2,4 s de áudio: arredonda para 3 s (0,05 min).
    assert usage["transcription_minutes"] == {
        "used": 0.1,
        "limit": 600,
        "default_limit": 600,
        "unit": "minutes",
        "percent_used": 0.0,
        "exceeded": False,
    }
    assert usage["llm_tokens"]["used"] == 0
    assert usage["llm_tokens"]["limit"] == 5_000_000
    assert usage["storage_bytes"] == {
        "used": GIB // 2,
        "limit": GIB,
        "default_limit": 100 * GIB,
        "unit": "bytes",
        "percent_used": 50.0,
        "exceeded": False,
    }

    api.act_as(ADMIN)
    patched = api.client.patch("/api/v1/institution", json={"phone": "(11) 3000-0000"})
    assert patched.status_code == 200
    assert patched.json()["usage"]["storage_bytes"]["used"] == GIB // 2


def test_storage_quota_blocks_upload_and_warns_admin_once(api: ApiContext) -> None:
    api.set_quota(quota_storage_bytes=1200)
    api.upload(size_bytes=1000)

    for _ in range(2):
        blocked = api.client.post(
            "/api/v1/media/uploads/init",
            json={
                "filename": "outra.mp4",
                "content_type": "video/mp4",
                "size_bytes": 1000,
                "duration_seconds": 60,
            },
        )
        assert blocked.status_code == 422
        assert blocked.headers["content-type"].startswith("application/problem+json")
        problem = blocked.json()
        assert problem["type"] == "https://api.docflow.com.br/errors/quota-exceeded"
        assert problem["status"] == 422
        assert problem["instance"] == "/api/v1/media/uploads/init"
        assert problem["request_id"]
        assert problem["quota"] == {
            "metric": "STORAGE_BYTES",
            "used": 1000,
            "limit": 1200,
            "requested": 1000,
            "resets_at": None,
        }

    exceeded = [m for m in api.sender.sent_messages if "Cota esgotada" in m.subject]
    assert len(exceeded) == 1
    assert [recipient.email for recipient in exceeded[0].recipients] == ["ana@alfa.org"]
    # O upload de 1000 de 1200 bytes passou de 80% e gerou o aviso preventivo.
    assert any("Cota em 80%" in m.subject for m in api.sender.sent_messages)


def test_deleting_media_releases_storage(api: ApiContext) -> None:
    api.set_quota(quota_storage_bytes=1500)
    media_id = api.upload(size_bytes=1000)

    assert api.client.delete(f"/api/v1/media/{media_id}").status_code == 204

    api.upload(size_bytes=1000)
    with api.factory() as db:
        quantities = sorted(
            db.scalars(
                select(UsageRecordModel.quantity).where(
                    UsageRecordModel.metric == UsageMetric.STORAGE_BYTES.value
                )
            ).all()
        )
    assert quantities == [-1000, 1000, 1000]


def test_transcription_is_recorded_once_and_blocked_when_quota_is_exhausted(
    api: ApiContext,
) -> None:
    media_id = api.upload(duration_seconds=30)
    api.set_quota(quota_transcription_minutes=1)

    first = api.client.post(f"/api/v1/media/{media_id}/transcribe", json={"language": "pt-BR"})
    assert first.status_code == 202
    assert first.json()["state"] == "COMPLETED"
    with api.factory() as db:
        records = db.scalars(
            select(UsageRecordModel).where(
                UsageRecordModel.metric == UsageMetric.TRANSCRIPTION_SECONDS.value
            )
        ).all()
        assert [(record.quantity, record.source_id) for record in records] == [
            (3, first.json()["id"])
        ]

    # Uma mídia de 2 min não cabe no minuto restante.
    longer = api.upload(duration_seconds=120)
    blocked = api.client.post("/api/v1/jobs", json={"type": "TRANSCRIPTION", "media_id": longer})
    assert blocked.status_code == 422
    assert blocked.json()["quota"]["metric"] == "TRANSCRIPTION_SECONDS"
    assert blocked.json()["quota"]["requested"] == 120
    assert blocked.json()["quota"]["resets_at"] is not None

    api.set_quota(quota_transcription_minutes=0)
    again = api.client.post(f"/api/v1/media/{longer}/transcribe", json={"language": "pt-BR"})
    assert again.status_code == 422
    assert "esgotada" in again.json()["detail"]


def test_document_generation_is_blocked_when_token_quota_is_exhausted(
    api: ApiContext,
) -> None:
    media_id = api.upload()
    job = api.client.post(f"/api/v1/media/{media_id}/transcribe", json={"language": "pt-BR"})
    assert job.json()["state"] == "COMPLETED"
    with api.factory() as db:
        transcript_id = db.scalar(
            select(TranscriptModel.id).where(TranscriptModel.media_id == media_id)
        )
        template_id = db.scalar(
            select(TemplateModel.id).where(TemplateModel.is_system_default.is_(True))
        )
    api.set_quota(quota_llm_tokens=0, ai_processing_enabled=True)

    response = api.client.post(
        "/api/v1/documents/generate",
        json={"template_id": template_id, "transcript_ids": [transcript_id]},
    )

    assert response.status_code == 422
    assert response.json()["quota"]["metric"] == "LLM_TOKENS"
    with api.factory() as db:
        assert (
            db.scalars(select(JobModel).where(JobModel.type == "DOCUMENT_GENERATION")).all() == []
        )


def test_changing_the_quota_keeps_alerts_consistent(api: ApiContext) -> None:
    service = QuotaService(Settings(), api.factory, api.sender)

    def consume(tokens: int) -> list[int]:
        with api.factory() as db:
            alerts = service.record_llm_tokens(
                db, INSTITUTION, input_tokens=tokens, output_tokens=0, source_type="test"
            )
            db.commit()
        service.notify(alerts)
        return [alert.threshold for alert in alerts]

    def claimed() -> list[tuple[str, int]]:
        with api.factory() as db:
            return sorted(
                (claim.metric, claim.threshold) for claim in db.scalars(select(QuotaAlertModel))
            )

    def set_tokens(limit: int) -> None:
        response = api.client.patch("/api/v1/institution", json={"quota_llm_tokens": limit})
        assert response.status_code == 200, response.text

    api.act_as(ADMIN)
    with api.factory() as db:
        # Aviso de outra métrica: não pode ser afetado pela alteração da cota de tokens.
        db.add(
            QuotaAlertModel(
                institution_id=INSTITUTION,
                metric=UsageMetric.STORAGE_BYTES.value,
                period=service.current_period().key,
                threshold=80,
            )
        )
        db.commit()
    set_tokens(1000)
    assert consume(1000) == [80, 100]
    assert len(api.sender.sent_messages) == 2

    # Aumentar a cota libera os avisos que o consumo deixou de atingir (50% de 2000)...
    set_tokens(2000)
    assert claimed() == [("STORAGE_BYTES", 80)]
    # ... e o aviso volta a ser enviado ao atingir 80% do novo limite no mesmo mês.
    assert consume(700) == [80]
    assert len(api.sender.sent_messages) == 3

    # Reduzir abaixo do consumo só esgota a cota: nenhum e-mail na alteração.
    set_tokens(1500)
    usage = api.client.get("/api/v1/institution").json()["usage"]["llm_tokens"]
    assert usage["exceeded"] is True
    assert len(api.sender.sent_messages) == 3
    # Percentual que o consumo continua atingindo mantém o registro (não reenvia).
    set_tokens(1800)
    assert claimed() == [("LLM_TOKENS", 80), ("STORAGE_BYTES", 80)]
    assert consume(100) == [100]
    assert consume(100) == []
    assert len(api.sender.sent_messages) == 4
