"""Trava de habilitação de IA em nuvem por instituição (RN-15, BE-21).

Nenhum áudio ou texto é enviado a provedor externo de IA (transcrição, geração, regeneração ou
revisão de documentos) enquanto `Institution.ai_processing_enabled` estiver desligado. O flag é
o `ai_cloud_enabled` citado em `docs/lgpd-governanca-dados.md` e só o ADMIN o altera
(`PATCH /api/v1/institutions/ai-processing-consent`).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from docflow.domain.jobs import JobType
from docflow.infra.database.models import InstitutionModel

AI_PROCESSING_DISABLED_MESSAGE = (
    "A instituição não habilitou o processamento por IA em nuvem (RN-15). "
    "Um administrador deve habilitá-lo antes de usar este recurso."
)

# Jobs que enviam áudio ou texto a um provedor externo de IA.
CLOUD_AI_JOB_TYPES = frozenset(
    {JobType.TRANSCRIPTION, JobType.DOCUMENT_GENERATION, JobType.DOCUMENT_REVIEW}
)


class AIProcessingDisabledError(PermissionError):
    """A instituição não habilitou o envio de conteúdo a provedores de IA em nuvem."""

    def __init__(self, message: str = AI_PROCESSING_DISABLED_MESSAGE) -> None:
        super().__init__(message)


def is_cloud_ai_job(job_type: str) -> bool:
    return job_type in {job.value for job in CLOUD_AI_JOB_TYPES}


def ensure_ai_processing_enabled(db: Session, institution_id: str) -> None:
    """Levanta `AIProcessingDisabledError` se a instituição não habilitou a IA em nuvem.

    A consulta deve rodar numa sessão já posicionada no tenant (RLS) da instituição.
    """
    institution = db.get(InstitutionModel, institution_id)
    if institution is None or not institution.ai_processing_enabled:
        raise AIProcessingDisabledError()
