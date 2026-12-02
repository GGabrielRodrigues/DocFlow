"""Registro de consumo, verificação de cotas e aviso ao administrador (BE-20, RN-16).

Pontos de registro:

- ``record_transcription``: job de transcrição concluído (duração do áudio);
- ``record_llm_tokens``: qualquer chamada ao LLM (geração, revisão, regeneração);
- ``record_media_stored`` / ``record_media_released``: ponto genérico de armazenamento,
  usado no upload e na exclusão de mídia e pela mídia gerada na compressão (WK-09/BE-27).

Os métodos ``record_*`` só adicionam lançamentos à sessão do chamador (que faz o commit) e
devolvem os avisos de cota que o lançamento disparou; depois do commit o chamador entrega
os avisos com ``notify``. Os bloqueios (``ensure_available``) levantam
``QuotaExceededError``, convertida pela API em ``422`` (RFC 9457).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from docflow.application.email_service import EmailNotificationService
from docflow.core.config import Settings
from docflow.domain.ports.email import EmailSender
from docflow.domain.usage import (
    GIB,
    QuotaAlert,
    QuotaExceededError,
    QuotaLimits,
    UsageMetric,
    UsagePeriod,
    crossed_thresholds,
    format_quantity,
    unreached_thresholds,
)
from docflow.infra.database.models import (
    InstitutionModel,
    MediaModel,
    QuotaAlertModel,
    UsageRecordModel,
    UserModel,
)

logger = logging.getLogger("docflow.usage")


@dataclass(frozen=True, slots=True)
class MetricUsage:
    metric: UsageMetric
    used: int
    limit: int
    default_limit: int


@dataclass(frozen=True, slots=True)
class UsageSnapshot:
    period: UsagePeriod
    metrics: dict[UsageMetric, MetricUsage]


def _set_tenant_context(db: Session, institution_id: str) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
            {"institution_id": institution_id},
        )


class QuotaService:
    def __init__(
        self,
        settings: Settings,
        session_factory: Callable[[], Session] | None = None,
        email_sender: EmailSender | None = None,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.email_sender = email_sender
        self.clock = clock

    # Limites e consumo -----------------------------------------------------------------

    def default_limits(self) -> QuotaLimits:
        """Cotas padrão das configurações (``DOCFLOW_QUOTA_*``)."""
        return QuotaLimits(
            transcription_seconds=self.settings.quota_transcription_minutes * 60,
            llm_tokens=self.settings.quota_llm_tokens,
            storage_bytes=self.settings.quota_storage_gb * GIB,
        )

    def limits(self, institution: InstitutionModel) -> QuotaLimits:
        defaults = self.default_limits()
        minutes = institution.quota_transcription_minutes
        tokens = institution.quota_llm_tokens
        storage = institution.quota_storage_bytes
        return QuotaLimits(
            transcription_seconds=(
                minutes * 60 if minutes is not None else defaults.transcription_seconds
            ),
            llm_tokens=tokens if tokens is not None else defaults.llm_tokens,
            storage_bytes=storage if storage is not None else defaults.storage_bytes,
        )

    def current_period(self) -> UsagePeriod:
        return UsagePeriod.containing(self.clock())

    def used(self, db: Session, institution_id: str, metric: UsageMetric) -> int:
        statement = select(func.coalesce(func.sum(UsageRecordModel.quantity), 0)).where(
            UsageRecordModel.institution_id == institution_id,
            UsageRecordModel.metric == metric.value,
        )
        if metric.is_monthly:
            period = self.current_period()
            statement = statement.where(
                UsageRecordModel.created_at >= period.start,
                UsageRecordModel.created_at < period.end,
            )
        return max(int(db.scalar(statement) or 0), 0)

    def snapshot(self, db: Session, institution: InstitutionModel) -> UsageSnapshot:
        limits = self.limits(institution)
        defaults = self.default_limits()
        return UsageSnapshot(
            period=self.current_period(),
            metrics={
                metric: MetricUsage(
                    metric=metric,
                    used=self.used(db, institution.id, metric),
                    limit=limits.for_metric(metric),
                    default_limit=defaults.for_metric(metric),
                )
                for metric in UsageMetric
            },
        )

    def ensure_available(
        self,
        db: Session,
        institution_id: str,
        metric: UsageMetric,
        requested: int = 0,
    ) -> None:
        """Bloqueia a solicitação se a cota estiver esgotada ou não comportar ``requested``."""
        institution = db.get(InstitutionModel, institution_id)
        if institution is None:
            return
        limit = self.limits(institution).for_metric(metric)
        used = self.used(db, institution_id, metric)
        if used >= limit or used + max(requested, 0) > limit:
            raise QuotaExceededError(
                institution_id=institution_id,
                metric=metric,
                used=used,
                limit=limit,
                requested=max(requested, 0),
                period=self.current_period() if metric.is_monthly else None,
            )

    # Registro --------------------------------------------------------------------------

    def record(
        self,
        db: Session,
        institution_id: str,
        metric: UsageMetric,
        quantity: int,
        *,
        source_type: str,
        source_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> list[QuotaAlert]:
        """Lança consumo na sessão do chamador; devolve os avisos de cota disparados."""
        if quantity == 0:
            return []
        if idempotency_key is not None:
            existing = db.scalar(
                select(UsageRecordModel.id).where(
                    UsageRecordModel.institution_id == institution_id,
                    UsageRecordModel.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                return []
        before = self.used(db, institution_id, metric)
        db.add(
            UsageRecordModel(
                institution_id=institution_id,
                metric=metric.value,
                quantity=quantity,
                source_type=source_type,
                source_id=source_id,
                idempotency_key=idempotency_key,
                created_at=self.clock(),
            )
        )
        db.flush()
        institution = db.get(InstitutionModel, institution_id)
        if institution is None:
            return []
        limit = self.limits(institution).for_metric(metric)
        after = before + quantity
        period_key = self.current_period().key
        return [
            QuotaAlert(
                institution_id=institution_id,
                metric=metric,
                threshold=threshold,
                used=after,
                limit=limit,
                period_key=period_key,
            )
            for threshold in crossed_thresholds(before, after, limit)
        ]

    def record_transcription(
        self, db: Session, institution_id: str, job_id: str, duration_seconds: float
    ) -> list[QuotaAlert]:
        return self.record(
            db,
            institution_id,
            UsageMetric.TRANSCRIPTION_SECONDS,
            max(math.ceil(duration_seconds), 0),
            source_type="job",
            source_id=job_id,
            idempotency_key=f"job:{job_id}:transcription",
        )

    def record_llm_tokens(
        self,
        db: Session,
        institution_id: str,
        *,
        input_tokens: int,
        output_tokens: int,
        source_type: str,
        source_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> list[QuotaAlert]:
        return self.record(
            db,
            institution_id,
            UsageMetric.LLM_TOKENS,
            max(input_tokens, 0) + max(output_tokens, 0),
            source_type=source_type,
            source_id=source_id,
            idempotency_key=idempotency_key,
        )

    def record_llm_tokens_now(
        self,
        institution_id: str,
        *,
        input_tokens: int,
        output_tokens: int,
        source_type: str,
        source_id: str | None = None,
    ) -> list[QuotaAlert]:
        """Registra tokens numa transação própria (a chamada já foi paga ao provedor)."""
        if self.session_factory is None:
            return []
        with self.session_factory() as db:
            _set_tenant_context(db, institution_id)
            alerts = self.record_llm_tokens(
                db,
                institution_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                source_type=source_type,
                source_id=source_id,
            )
            db.commit()
        return alerts

    def record_media_stored(
        self, db: Session, institution_id: str, media_id: str, size_bytes: int
    ) -> list[QuotaAlert]:
        """Ponto genérico de armazenamento: mídia enviada ou gerada (ex.: compressão)."""
        return self.record(
            db,
            institution_id,
            UsageMetric.STORAGE_BYTES,
            max(size_bytes, 0),
            source_type="media",
            source_id=media_id,
            idempotency_key=f"media:{media_id}:stored",
        )

    def record_media_released(self, db: Session, institution_id: str, media_id: str) -> None:
        """Devolve ao saldo o que a mídia ocupava (só se ela tiver sido contabilizada)."""
        stored = db.scalar(
            select(UsageRecordModel.quantity).where(
                UsageRecordModel.institution_id == institution_id,
                UsageRecordModel.idempotency_key == f"media:{media_id}:stored",
            )
        )
        if stored:
            self.record(
                db,
                institution_id,
                UsageMetric.STORAGE_BYTES,
                -int(stored),
                source_type="media",
                source_id=media_id,
                idempotency_key=f"media:{media_id}:released",
            )

    # Avisos ----------------------------------------------------------------------------

    def release_alerts_for_new_limits(
        self, db: Session, institution: InstitutionModel, metrics: Iterable[UsageMetric]
    ) -> None:
        """Libera os avisos do período que o novo limite deixou de atingir.

        Os avisos valem uma vez por métrica, percentual e mês (``quota_alerts``). Se o
        administrador aumenta a cota depois de um aviso, o consumo volta a ficar abaixo do
        percentual avisado; apagar esse registro permite avisar de novo quando o consumo
        atingir o percentual do novo limite no mesmo mês. Avisos de percentuais que o
        consumo continua atingindo são mantidos (não há novo e-mail). Roda na sessão do
        chamador, antes do commit da alteração da cota.
        """
        limits = self.limits(institution)
        period_key = self.current_period().key
        for metric in metrics:
            stale = unreached_thresholds(
                self.used(db, institution.id, metric), limits.for_metric(metric)
            )
            if stale:
                db.execute(
                    delete(QuotaAlertModel).where(
                        QuotaAlertModel.institution_id == institution.id,
                        QuotaAlertModel.metric == metric.value,
                        QuotaAlertModel.period == period_key,
                        QuotaAlertModel.threshold.in_(stale),
                    )
                )

    def exceeded_alert(self, error: QuotaExceededError) -> QuotaAlert:
        return QuotaAlert(
            institution_id=error.institution_id,
            metric=error.metric,
            threshold=100,
            used=error.used,
            limit=error.limit,
            period_key=self.current_period().key,
        )

    def notify(self, alerts: Iterable[QuotaAlert]) -> None:
        """Envia cada aviso uma única vez por métrica, limite e período; nunca levanta."""
        if self.session_factory is None or self.email_sender is None:
            return
        for alert in alerts:
            try:
                self._notify_once(alert)
            except Exception as error:
                logger.warning(
                    "Falha ao enviar aviso de cota %s/%s da instituição %s: %s",
                    alert.metric.value,
                    alert.threshold,
                    alert.institution_id,
                    error,
                )

    def _notify_once(self, alert: QuotaAlert) -> None:
        assert self.session_factory is not None and self.email_sender is not None
        with self.session_factory() as db:
            _set_tenant_context(db, alert.institution_id)
            claim = QuotaAlertModel(
                institution_id=alert.institution_id,
                metric=alert.metric.value,
                period=alert.period_key,
                threshold=alert.threshold,
            )
            db.add(claim)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                return
            institution = db.get(InstitutionModel, alert.institution_id)
            admins = list(
                db.scalars(
                    select(UserModel).where(
                        UserModel.institution_id == alert.institution_id,
                        UserModel.role == "ADMIN",
                        UserModel.status == "ACTIVE",
                    )
                )
            )
            delivered = self._send(alert, institution, admins)
            if not delivered:
                # Ninguém recebeu: libera o aviso para nova tentativa no próximo evento.
                _set_tenant_context(db, alert.institution_id)
                db.delete(claim)
                db.commit()

    def _send(
        self,
        alert: QuotaAlert,
        institution: InstitutionModel | None,
        admins: list[UserModel],
    ) -> bool:
        assert self.email_sender is not None
        service = EmailNotificationService(sender=self.email_sender)
        period = self.current_period()
        renewal = f"{period.end:%d/%m/%Y} (UTC)" if alert.metric.is_monthly else None
        percent = alert.threshold
        delivered = False
        for admin in admins:
            try:
                service.send_quota_alert_sync(
                    recipient_email=admin.email,
                    recipient_name=admin.name,
                    institution_name=institution.name if institution else "sua instituição",
                    resource=alert.metric.label,
                    used=format_quantity(alert.metric, alert.used),
                    limit=format_quantity(alert.metric, alert.limit),
                    percent=percent,
                    renewal=renewal,
                    settings_url=f"{self.settings.web_base_url}/institution",
                )
                delivered = True
            except Exception as error:
                logger.warning("Falha ao enviar aviso de cota para %s: %s", admin.id, error)
        return delivered


def media_transcription_seconds(media: MediaModel) -> int:
    """Duração estimada a transcrever: a medida pelo ffprobe ou, na falta, a declarada."""
    duration = media.duration_seconds or media.declared_duration_seconds or 0
    return max(math.ceil(duration), 0)


def quota_problem_extension(error: QuotaExceededError) -> dict[str, Any]:
    """Membro de extensão ``quota`` do Problem Details de cota esgotada."""
    return {
        "metric": error.metric.value,
        "used": error.used,
        "limit": error.limit,
        "requested": error.requested,
        "resets_at": error.period.end.isoformat() if error.period else None,
    }
