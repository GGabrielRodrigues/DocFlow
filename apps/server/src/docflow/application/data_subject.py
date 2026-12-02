"""Atendimento às solicitações de titulares de dados (BE-21, RF-31, Art. 18 da LGPD).

O titular aqui é um usuário da instituição. A exportação reúne os dados pessoais e os registros
de atividade ligados a ele; a exclusão anonimiza o cadastro em vez de apagá-lo, porque a autoria
de documentos (inclusive aprovados), versões, edições de transcrição e a trilha de auditoria
precisam continuar íntegras (RN-04, RN-11, RN-14 e Art. 16, I da LGPD). Os vínculos por `id`
permanecem, mas deixam de identificar a pessoa.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from docflow.domain.lgpd import (
    ANONYMIZED_PASSWORD_PREFIX,
    ANONYMIZED_USER_NAME,
    DataSubjectRequestError,
    anonymized_email,
)
from docflow.infra.database.models import (
    AuditLogModel,
    DocumentModel,
    DocumentVersionModel,
    JobModel,
    MediaModel,
    MediaShareModel,
    TemplateModel,
    TranscriptEditModel,
    UserModel,
)


class DataSubjectNotFoundError(LookupError):
    """Usuário inexistente ou de outra instituição (nunca revela a existência entre tenants)."""


@dataclass(frozen=True, slots=True)
class ErasureResult:
    user_id: str
    anonymized_at: datetime
    already_anonymized: bool
    media_shares_removed: int


class DataSubjectService:
    def __init__(
        self,
        db: Session,
        institution_id: str,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.db = db
        self.institution_id = institution_id
        self.clock = clock

    def get_subject(self, user_id: str) -> UserModel:
        user = self.db.scalar(
            select(UserModel).where(
                UserModel.id == user_id,
                UserModel.institution_id == self.institution_id,
            )
        )
        if user is None:
            raise DataSubjectNotFoundError("Titular não encontrado")
        return user

    def export(self, user_id: str) -> dict[str, Any]:
        """Pacote estruturado (JSON) com os dados pessoais e registros ligados ao titular."""
        user = self.get_subject(user_id)
        tenant = self.institution_id
        db = self.db
        media = db.scalars(
            select(MediaModel)
            .where(MediaModel.institution_id == tenant, MediaModel.author_id == user.id)
            .order_by(MediaModel.created_at)
        ).all()
        shared_media_ids = db.scalars(
            select(MediaShareModel.media_id)
            .join(MediaModel, MediaModel.id == MediaShareModel.media_id)
            .where(MediaModel.institution_id == tenant, MediaShareModel.user_id == user.id)
            .order_by(MediaShareModel.media_id)
        ).all()
        documents = db.scalars(
            select(DocumentModel)
            .where(DocumentModel.institution_id == tenant, DocumentModel.author_id == user.id)
            .order_by(DocumentModel.created_at)
        ).all()
        versions = db.scalars(
            select(DocumentVersionModel)
            .where(
                DocumentVersionModel.institution_id == tenant,
                DocumentVersionModel.editor_id == user.id,
            )
            .order_by(DocumentVersionModel.created_at)
        ).all()
        transcript_edits = db.scalars(
            select(TranscriptEditModel)
            .where(
                TranscriptEditModel.institution_id == tenant,
                TranscriptEditModel.editor_id == user.id,
            )
            .order_by(TranscriptEditModel.created_at)
        ).all()
        jobs = db.scalars(
            select(JobModel)
            .where(JobModel.institution_id == tenant, JobModel.requested_by_id == user.id)
            .order_by(JobModel.created_at)
        ).all()
        templates = db.scalars(
            select(TemplateModel)
            .where(TemplateModel.institution_id == tenant, TemplateModel.created_by_id == user.id)
            .order_by(TemplateModel.created_at)
        ).all()
        audit_events = db.scalars(
            select(AuditLogModel)
            .where(AuditLogModel.institution_id == tenant, AuditLogModel.user_id == user.id)
            .order_by(AuditLogModel.created_at)
        ).all()
        # Conteúdos (texto de transcrições, seções de documentos, detalhes de auditoria) não
        # entram no pacote: podem conter dados de terceiros e pertencem à instituição.
        return {
            "user": {
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "role": user.role,
                "status": user.status,
                "created_at": user.created_at,
                "anonymized_at": user.anonymized_at,
            },
            "media": [
                {
                    "id": item.id,
                    "original_filename": item.original_filename,
                    "content_type": item.content_type,
                    "size_bytes": item.size_bytes,
                    "status": item.status,
                    "created_at": item.created_at,
                }
                for item in media
            ],
            "shared_media_ids": list(shared_media_ids),
            "documents": [
                {
                    "id": item.id,
                    "title": item.title,
                    "status": item.status,
                    "current_version_number": item.current_version_number,
                    "created_at": item.created_at,
                    "updated_at": item.updated_at,
                }
                for item in documents
            ],
            "document_versions": [
                {
                    "document_id": item.document_id,
                    "version_number": item.version_number,
                    "status": item.status,
                    "change_type": item.change_type,
                    "created_at": item.created_at,
                }
                for item in versions
            ],
            "transcript_edits": [
                {
                    "transcript_id": item.transcript_id,
                    "version": item.version,
                    "action": item.action,
                    "created_at": item.created_at,
                }
                for item in transcript_edits
            ],
            "jobs": [
                {
                    "id": item.id,
                    "type": item.type,
                    "state": item.state,
                    "created_at": item.created_at,
                }
                for item in jobs
            ],
            "templates": [
                {"id": item.id, "name": item.name, "created_at": item.created_at}
                for item in templates
            ],
            "audit_events": [
                {
                    "id": item.id,
                    "action": item.action,
                    "resource_type": item.resource_type,
                    "resource_id": item.resource_id,
                    "ip_address": item.ip_address,
                    "created_at": item.created_at,
                }
                for item in audit_events
            ],
        }

    def erase(self, user_id: str, *, requested_by_id: str) -> ErasureResult:
        """Anonimiza o titular. Idempotente: um titular já anonimizado não é alterado de novo."""
        user = self.get_subject(user_id)
        if user.anonymized_at is not None:
            anonymized_at = user.anonymized_at
            if anonymized_at.tzinfo is None:  # SQLite não guarda o fuso; o valor é UTC.
                anonymized_at = anonymized_at.replace(tzinfo=UTC)
            return ErasureResult(
                user_id=user.id,
                anonymized_at=anonymized_at,
                already_anonymized=True,
                media_shares_removed=0,
            )
        if user.id == requested_by_id:
            raise DataSubjectRequestError(
                "Um administrador não pode excluir os próprios dados; peça a outro administrador"
            )
        if user.role.strip().upper() == "ADMIN" and user.status.strip().upper() == "ACTIVE":
            other_admins = self.db.scalar(
                select(func.count())
                .select_from(UserModel)
                .where(
                    UserModel.institution_id == self.institution_id,
                    UserModel.id != user.id,
                    func.upper(UserModel.role) == "ADMIN",
                    func.upper(UserModel.status) == "ACTIVE",
                )
            )
            if not other_admins:
                raise DataSubjectRequestError(
                    "A instituição precisa manter ao menos um administrador ativo (RN-02)"
                )

        now = self.clock()
        user.name = ANONYMIZED_USER_NAME
        user.email = anonymized_email(user.id)
        user.password_hash = f"{ANONYMIZED_PASSWORD_PREFIX}{secrets.token_hex(16)}"
        user.status = "INACTIVE"
        user.anonymized_at = now
        shares = self.db.execute(delete(MediaShareModel).where(MediaShareModel.user_id == user.id))
        return ErasureResult(
            user_id=user.id,
            anonymized_at=now,
            already_anonymized=False,
            media_shares_removed=int(getattr(shares, "rowcount", 0) or 0),
        )


__all__ = [
    "DataSubjectNotFoundError",
    "DataSubjectService",
    "ErasureResult",
]
