"""Solicitações de titulares de dados (BE-21, RF-31).

`POST /api/v1/lgpd/data-subject-requests`, restrito ao ADMIN da instituição, segue o fluxo da
seção 7.1 de `docs/lgpd-governanca-dados.md`: a instituição valida a identidade do titular e a
base legal, e a API executa a exportação ou a exclusão (anonimização) isolada no tenant,
gravando um evento imutável na auditoria sem dados pessoais nos detalhes.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.authorization import require_permission
from docflow.application.data_subject import DataSubjectNotFoundError, DataSubjectService
from docflow.domain.audit import AuditAction, AuditResourceType
from docflow.domain.lgpd import DataSubjectRequestError, DataSubjectRequestType
from docflow.domain.users import Permission
from docflow.infra.database.models import AuditLogModel, UserModel


class DataSubjectRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_type: DataSubjectRequestType = Field(
        description="`EXPORT` devolve os dados do titular; `DELETE` anonimiza o titular"
    )
    subject_user_id: UUID = Field(description="Usuário da instituição titular dos dados")


class SubjectProfile(BaseModel):
    id: UUID
    name: str
    email: str
    role: str
    status: str
    created_at: datetime
    anonymized_at: datetime | None


class SubjectMedia(BaseModel):
    id: UUID
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    created_at: datetime


class SubjectDocument(BaseModel):
    id: UUID
    title: str
    status: str
    current_version_number: int
    created_at: datetime
    updated_at: datetime


class SubjectDocumentVersion(BaseModel):
    document_id: UUID
    version_number: int
    status: str
    change_type: str
    created_at: datetime


class SubjectTranscriptEdit(BaseModel):
    transcript_id: UUID
    version: int
    action: str
    created_at: datetime


class SubjectJob(BaseModel):
    id: UUID
    type: str
    state: str
    created_at: datetime


class SubjectTemplate(BaseModel):
    id: UUID
    name: str
    created_at: datetime


class SubjectAuditEvent(BaseModel):
    id: UUID
    action: str
    resource_type: str
    resource_id: str | None
    ip_address: str | None
    created_at: datetime


class DataSubjectExport(BaseModel):
    """Pacote de portabilidade/acesso (Art. 18, II e V). Não inclui conteúdo de transcrições,
    seções de documentos nem detalhes de auditoria, que podem conter dados de terceiros."""

    user: SubjectProfile
    media: list[SubjectMedia]
    shared_media_ids: list[UUID]
    documents: list[SubjectDocument]
    document_versions: list[SubjectDocumentVersion]
    transcript_edits: list[SubjectTranscriptEdit]
    jobs: list[SubjectJob]
    templates: list[SubjectTemplate]
    audit_events: list[SubjectAuditEvent]


class DataSubjectErasure(BaseModel):
    """Comprovante de eliminação por anonimização (Art. 18, IV e VI; Art. 16, I)."""

    anonymized_at: datetime
    already_anonymized: bool = Field(
        description="`true` se o titular já estava anonimizado; nada foi alterado de novo"
    )
    media_shares_removed: int
    retained: list[str] = Field(
        description="Registros mantidos por obrigação legal ou integridade (sem identificar o titular)"
    )


class DataSubjectRequestResponse(BaseModel):
    request_type: DataSubjectRequestType
    subject_user_id: UUID
    processed_at: datetime
    export: DataSubjectExport | None = Field(default=None, description="Presente em `EXPORT`")
    erasure: DataSubjectErasure | None = Field(default=None, description="Presente em `DELETE`")


RETAINED_AFTER_ERASURE = [
    "Autoria de documentos e versões (inclusive aprovados), vinculada ao usuário anonimizado",
    "Histórico de edições de transcrição, vinculado ao usuário anonimizado",
    "Mídias enviadas pelo titular, que seguem a política de retenção da instituição",
    "Trilha de auditoria imutável (guarda legal mínima de 6 meses)",
]


def _set_tenant_context(db: Session, institution_id: str) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
            {"institution_id": institution_id},
        )


def create_lgpd_router(session_factory: sessionmaker[Session]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/lgpd", tags=["lgpd"])

    @router.post(
        "/data-subject-requests",
        response_model=DataSubjectRequestResponse,
        summary="Exporta ou exclui (anonimiza) os dados pessoais de um titular",
    )
    def create_data_subject_request(
        payload: DataSubjectRequestCreate,
        request: Request,
        current_user: UserModel = Depends(
            require_permission(Permission.MANAGE_DATA_SUBJECT_REQUESTS)
        ),
    ) -> DataSubjectRequestResponse:
        institution_id = current_user.institution_id
        subject_id = str(payload.subject_user_id)
        with session_factory() as db:
            _set_tenant_context(db, institution_id)
            service = DataSubjectService(db, institution_id)
            export: DataSubjectExport | None = None
            erasure: DataSubjectErasure | None = None
            try:
                if payload.request_type is DataSubjectRequestType.EXPORT:
                    export = DataSubjectExport.model_validate(service.export(subject_id))
                    action = AuditAction.LGPD_DATA_SUBJECT_EXPORTED
                    details: dict[str, object] = {"request_type": payload.request_type.value}
                else:
                    result = service.erase(subject_id, requested_by_id=current_user.id)
                    erasure = DataSubjectErasure(
                        anonymized_at=result.anonymized_at,
                        already_anonymized=result.already_anonymized,
                        media_shares_removed=result.media_shares_removed,
                        retained=RETAINED_AFTER_ERASURE,
                    )
                    action = AuditAction.LGPD_DATA_SUBJECT_DELETED
                    details = {
                        "request_type": payload.request_type.value,
                        "already_anonymized": result.already_anonymized,
                        "media_shares_removed": result.media_shares_removed,
                    }
            except DataSubjectNotFoundError as error:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
                ) from error
            except DataSubjectRequestError as error:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=str(error)
                ) from error

            db.add(
                AuditLogModel(
                    institution_id=institution_id,
                    user_id=current_user.id,
                    action=action.value,
                    resource_type=AuditResourceType.USER.value,
                    resource_id=subject_id,
                    details=details,
                    ip_address=request.client.host if request.client else None,
                )
            )
            db.commit()
        return DataSubjectRequestResponse(
            request_type=payload.request_type,
            subject_user_id=payload.subject_user_id,
            processed_at=datetime.now(UTC),
            export=export,
            erasure=erasure,
        )

    return router
