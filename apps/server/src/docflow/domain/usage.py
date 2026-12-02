"""Cotas e consumo por instituição (BE-20, RN-16, RNF-16).

Três métricas são controladas:

- ``TRANSCRIPTION_SECONDS``: duração do áudio transcrito no mês corrente (UTC);
- ``LLM_TOKENS``: tokens de entrada + saída consumidos pelo LLM no mês corrente (UTC);
- ``STORAGE_BYTES``: bytes de mídia armazenados agora (saldo acumulado, sem período).

A compressão de vídeo não tem cota (RN-16), mas a mídia gerada por ela ocupa
armazenamento e entra no saldo de ``STORAGE_BYTES``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

# Percentuais da cota que disparam aviso ao administrador (um e-mail por limite e período).
ALERT_THRESHOLDS: tuple[int, ...] = (80, 100)

GIB = 1024**3

# Limites aceitos ao alterar a cota de uma instituição (nas unidades expostas em ``usage``).
# Servem só para barrar valores absurdos digitados por engano.
MAX_QUOTA_TRANSCRIPTION_MINUTES = 1_000_000  # ~16,6 mil horas por mês
MAX_QUOTA_LLM_TOKENS = 10_000_000_000  # 10 bilhões de tokens por mês
MAX_QUOTA_STORAGE_BYTES = 100 * 1024**4  # 100 TiB


class UsageMetric(StrEnum):
    TRANSCRIPTION_SECONDS = "TRANSCRIPTION_SECONDS"
    LLM_TOKENS = "LLM_TOKENS"
    STORAGE_BYTES = "STORAGE_BYTES"

    @property
    def is_monthly(self) -> bool:
        return self is not UsageMetric.STORAGE_BYTES

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    UsageMetric.TRANSCRIPTION_SECONDS: "transcrição",
    UsageMetric.LLM_TOKENS: "tokens de IA",
    UsageMetric.STORAGE_BYTES: "armazenamento",
}


@dataclass(frozen=True, slots=True)
class UsagePeriod:
    """Mês civil em UTC usado nas cotas mensais."""

    start: datetime
    end: datetime

    @property
    def key(self) -> str:
        return self.start.strftime("%Y-%m")

    @classmethod
    def containing(cls, moment: datetime) -> UsagePeriod:
        moment = moment.astimezone(UTC) if moment.tzinfo else moment.replace(tzinfo=UTC)
        start = datetime(moment.year, moment.month, 1, tzinfo=UTC)
        if moment.month == 12:
            end = datetime(moment.year + 1, 1, 1, tzinfo=UTC)
        else:
            end = datetime(moment.year, moment.month + 1, 1, tzinfo=UTC)
        return cls(start=start, end=end)


@dataclass(frozen=True, slots=True)
class QuotaLimits:
    """Limites efetivos de uma instituição, nas unidades das métricas."""

    transcription_seconds: int
    llm_tokens: int
    storage_bytes: int

    def for_metric(self, metric: UsageMetric) -> int:
        if metric is UsageMetric.TRANSCRIPTION_SECONDS:
            return self.transcription_seconds
        if metric is UsageMetric.LLM_TOKENS:
            return self.llm_tokens
        return self.storage_bytes


@dataclass(frozen=True, slots=True)
class QuotaAlert:
    """Aviso de que uma cota atingiu um percentual (80% ou 100%) no período."""

    institution_id: str
    metric: UsageMetric
    threshold: int
    used: int
    limit: int
    period_key: str


def unreached_thresholds(used: int, limit: int) -> list[int]:
    """Percentuais de alerta que ``used`` ainda não atingiu com o limite ``limit``."""
    if limit <= 0:
        return []
    return [threshold for threshold in ALERT_THRESHOLDS if used * 100 < threshold * limit]


def crossed_thresholds(before: int, after: int, limit: int) -> list[int]:
    """Percentuais de alerta ultrapassados ao passar de ``before`` para ``after``."""
    if limit <= 0 or after <= before:
        return []
    return [
        threshold
        for threshold in ALERT_THRESHOLDS
        if before * 100 < threshold * limit <= after * 100
    ]


def format_quantity(metric: UsageMetric, value: int) -> str:
    """Quantidade legível em pt-BR (minutos, tokens ou GB)."""
    if metric is UsageMetric.TRANSCRIPTION_SECONDS:
        return f"{_decimal(value / 60)} min"
    if metric is UsageMetric.LLM_TOKENS:
        return f"{value:,} tokens".replace(",", ".")
    return f"{_decimal(value / GIB, 2)} GB"


def _decimal(value: float, digits: int = 1) -> str:
    return f"{value:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")


class QuotaExceededError(Exception):
    """Nova solicitação bloqueada porque a cota da instituição está esgotada (RN-16)."""

    def __init__(
        self,
        *,
        institution_id: str,
        metric: UsageMetric,
        used: int,
        limit: int,
        requested: int,
        period: UsagePeriod | None,
    ) -> None:
        self.institution_id = institution_id
        self.metric = metric
        self.used = used
        self.limit = limit
        self.requested = requested
        self.period = period
        super().__init__(self.detail)

    @property
    def detail(self) -> str:
        scope = "mensal de " if self.metric.is_monthly else "de "
        base = (
            f"A cota {scope}{self.metric.label} da instituição está esgotada: "
            f"{format_quantity(self.metric, self.used)} usados de "
            f"{format_quantity(self.metric, self.limit)}."
        )
        if self.used < self.limit:
            base = (
                f"A cota {scope}{self.metric.label} da instituição não comporta esta "
                f"solicitação ({format_quantity(self.metric, self.requested)}): "
                f"{format_quantity(self.metric, self.used)} usados de "
                f"{format_quantity(self.metric, self.limit)}."
            )
        if self.period is not None:
            return f"{base} A cota é renovada em {self.period.end:%d/%m/%Y} (UTC)."
        return f"{base} Libere espaço excluindo mídias ou fale com o suporte."
