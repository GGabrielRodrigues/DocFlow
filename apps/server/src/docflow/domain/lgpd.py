"""Regras de retenção e de direitos do titular (LGPD — RF-30, RF-31, RN-14, RN-15).

Referência: `docs/lgpd-governanca-dados.md`, seções 5 (retenção) e 7 (direitos do titular).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum

# Prazo padrão de retenção de mídias e transcrições (seção 5.1 do documento de LGPD).
DEFAULT_RETENTION_DAYS = 90
# Limites aceitos em `PATCH /api/v1/institution`. O mínimo evita que um erro de digitação
# (ex.: 1 em vez de 10) apague de uma vez as gravações da instituição; o máximo (10 anos)
# evita retenção indefinida, contrária ao princípio da necessidade (Art. 6º, III).
MIN_RETENTION_DAYS = 7
MAX_RETENTION_DAYS = 3650

# Texto usado no lugar do nome de um usuário anonimizado: mantém a autoria dos documentos
# legível sem identificar o titular (RN-04, Art. 16 da LGPD).
ANONYMIZED_USER_NAME = "Titular anonimizado"
ANONYMIZED_EMAIL_DOMAIN = "anonimizado.invalid"
# Prefixo de hash que nenhum algoritmo reconhece: a verificação de credencial sempre falha.
ANONYMIZED_HASH_PREFIX = "anonimizado$"


class RetentionPolicyError(ValueError):
    """Prazo de retenção fora do intervalo permitido."""


class DataSubjectRequestType(StrEnum):
    """Tipos de solicitação de titular atendidos pela API (RF-31)."""

    EXPORT = "EXPORT"
    DELETE = "DELETE"


class DataSubjectRequestError(ValueError):
    """Solicitação de titular que não pode ser atendida (ex.: último administrador ativo)."""


def validate_retention_days(days: int) -> int:
    if isinstance(days, bool) or not isinstance(days, int):
        raise RetentionPolicyError("O prazo de retenção deve ser um número inteiro de dias")
    if not MIN_RETENTION_DAYS <= days <= MAX_RETENTION_DAYS:
        raise RetentionPolicyError(
            f"O prazo de retenção deve ficar entre {MIN_RETENTION_DAYS} e {MAX_RETENTION_DAYS} dias"
        )
    return days


def retention_cutoff(now: datetime, retention_days: int) -> datetime:
    """Mídias criadas antes deste instante estão expiradas (RN-14)."""
    return now - timedelta(days=retention_days)


def anonymized_email(user_id: str) -> str:
    """E-mail não roteável e único por usuário, preservando a restrição de unicidade."""
    return f"titular-{user_id}@{ANONYMIZED_EMAIL_DOMAIN}"
