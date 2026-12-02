from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.quotas import get_quota_service
from docflow.api.routers.auth import get_current_user
from docflow.api.schemas import APIRequestModel
from docflow.application.identity import RegisterInstitution
from docflow.application.usage import MetricUsage, QuotaService, UsageSnapshot
from docflow.domain.audit import AuditAction
from docflow.domain.identity import (
    INSTITUTION_PROFILE_FIELDS,
    DomainValidationError,
    InstitutionProfileChanges,
    RegistrationConflictError,
)
from docflow.domain.lgpd import (
    MAX_RETENTION_DAYS,
    MIN_RETENTION_DAYS,
    RetentionPolicyError,
    validate_retention_days,
)
from docflow.domain.usage import (
    MAX_QUOTA_LLM_TOKENS,
    MAX_QUOTA_STORAGE_BYTES,
    MAX_QUOTA_TRANSCRIPTION_MINUTES,
    UsageMetric,
)
from docflow.infra.database.models import AuditLogModel, InstitutionModel, UserModel
from docflow.infra.identity import SqlAlchemyRegistrationRepository


class InstitutionRegistrationData(APIRequestModel):
    name: str = Field(min_length=1, max_length=255)
    institution_type: str = Field(min_length=1, max_length=50)
    cnpj: str = Field(min_length=14, max_length=18)
    email: str = Field(min_length=3, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=500)


class AdministratorRegistrationData(APIRequestModel):
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)


class RegistrationRequest(APIRequestModel):
    institution: InstitutionRegistrationData
    administrator: AdministratorRegistrationData


class InstitutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    institution_type: str
    cnpj: str
    email: str
    phone: str | None
    address: str | None
    allow_author_self_approval: bool = False


class AdministratorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    institution_id: UUID
    name: str
    email: str
    role: str
    status: str


class RegistrationResponse(BaseModel):
    institution: InstitutionResponse
    administrator: AdministratorResponse


class AIProcessingConsentUpdate(APIRequestModel):
    enabled: bool = Field(strict=True)


class AIProcessingConsentResponse(BaseModel):
    institution_id: UUID
    enabled: bool


class DocumentApprovalPolicyUpdate(APIRequestModel):
    allow_author_self_approval: bool = Field(strict=True)


class DocumentApprovalPolicyResponse(BaseModel):
    institution_id: UUID
    allow_author_self_approval: bool


class QuotaMetricResponse(BaseModel):
    """Consumo de uma métrica e a cota efetiva da instituição."""

    used: float = Field(description="Consumo na unidade indicada")
    limit: float = Field(description="Cota efetiva na unidade indicada")
    default_limit: float = Field(
        description="Cota padrão da plataforma na unidade indicada (vale quando não há cota própria)"
    )
    unit: Literal["minutes", "tokens", "bytes"]
    percent_used: float = Field(description="Percentual da cota já consumido (pode passar de 100)")
    exceeded: bool = Field(description="Cota esgotada: novas solicitações são bloqueadas")


class InstitutionUsageResponse(BaseModel):
    """Consumo e cotas (BE-20, RN-16). Transcrição e tokens valem no mês civil (UTC)."""

    period_start: datetime
    period_end: datetime = Field(description="Renovação das cotas mensais (exclusivo)")
    transcription_minutes: QuotaMetricResponse
    llm_tokens: QuotaMetricResponse = Field(description="Tokens de entrada + saída do LLM")
    storage_bytes: QuotaMetricResponse = Field(
        description="Mídias armazenadas agora (inclui mídias geradas pela compressão)"
    )


_METRIC_UNITS: dict[UsageMetric, tuple[Literal["minutes", "tokens", "bytes"], int]] = {
    UsageMetric.TRANSCRIPTION_SECONDS: ("minutes", 60),
    UsageMetric.LLM_TOKENS: ("tokens", 1),
    UsageMetric.STORAGE_BYTES: ("bytes", 1),
}


def _metric_response(usage: MetricUsage) -> QuotaMetricResponse:
    unit, divisor = _METRIC_UNITS[usage.metric]
    percent = 100.0 if usage.limit <= 0 else round(usage.used * 100 / usage.limit, 1)
    return QuotaMetricResponse(
        used=round(usage.used / divisor, 1),
        limit=usage.limit / divisor,
        default_limit=usage.default_limit / divisor,
        unit=unit,
        percent_used=percent,
        exceeded=usage.used >= usage.limit,
    )


def usage_response(snapshot: UsageSnapshot) -> InstitutionUsageResponse:
    return InstitutionUsageResponse(
        period_start=snapshot.period.start,
        period_end=snapshot.period.end,
        transcription_minutes=_metric_response(snapshot.metrics[UsageMetric.TRANSCRIPTION_SECONDS]),
        llm_tokens=_metric_response(snapshot.metrics[UsageMetric.LLM_TOKENS]),
        storage_bytes=_metric_response(snapshot.metrics[UsageMetric.STORAGE_BYTES]),
    )


class InstitutionDetailResponse(BaseModel):
    """Dados da instituição do usuário autenticado (`GET/PATCH /api/v1/institution`)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    institution_type: str
    cnpj: str
    email: str
    phone: str | None
    address: str | None
    ai_processing_enabled: bool = Field(
        description="Consentimento institucional para processamento por IA em nuvem (RN-15)"
    )
    allow_author_self_approval: bool = Field(
        description="Se o autor pode aprovar o próprio documento (RN-07)"
    )
    retention_days: int = Field(
        description=(
            "Prazo de retenção, em dias, de mídias e transcrições; ao expirar, a mídia original "
            "e seus dados derivados são excluídos e os documentos permanecem (RN-14)"
        )
    )
    quota_transcription_minutes: int | None = Field(
        default=None,
        description="Cota mensal própria de transcrição, em minutos; `null` usa o padrão",
    )
    quota_llm_tokens: int | None = Field(
        default=None, description="Cota mensal própria de tokens do LLM; `null` usa o padrão"
    )
    quota_storage_bytes: int | None = Field(
        default=None,
        description="Cota própria de armazenamento, em bytes; `null` usa o padrão",
    )
    created_at: datetime
    usage: InstitutionUsageResponse | None = Field(
        default=None, description="Consumo e cotas da instituição (RN-16)"
    )


def _detail(
    session: Session, institution: InstitutionModel, quotas: QuotaService
) -> InstitutionDetailResponse:
    detail = InstitutionDetailResponse.model_validate(institution)
    detail.usage = usage_response(quotas.snapshot(session, institution))
    return detail


class InstitutionProfileUpdate(APIRequestModel):
    """Campos editáveis pelo administrador; CNPJ e tipo são imutáveis (campos extras geram 422)."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50, description="Vazio ou `null` limpa")
    address: str | None = Field(default=None, max_length=500, description="Vazio ou `null` limpa")
    retention_days: int | None = Field(
        default=None,
        ge=MIN_RETENTION_DAYS,
        le=MAX_RETENTION_DAYS,
        strict=True,
        description=(
            f"Prazo de retenção de mídias e transcrições, entre {MIN_RETENTION_DAYS} e "
            f"{MAX_RETENTION_DAYS} dias (RN-14); não aceita `null`"
        ),
    )
    quota_transcription_minutes: int | None = Field(
        default=None,
        ge=1,
        le=MAX_QUOTA_TRANSCRIPTION_MINUTES,
        strict=True,
        description=(
            "Cota mensal de transcrição, em minutos (mesma unidade de "
            f"`usage.transcription_minutes`), entre 1 e {MAX_QUOTA_TRANSCRIPTION_MINUTES}; "
            "`null` volta ao padrão da plataforma (RN-16)"
        ),
    )
    quota_llm_tokens: int | None = Field(
        default=None,
        ge=1,
        le=MAX_QUOTA_LLM_TOKENS,
        strict=True,
        description=(
            f"Cota mensal de tokens do LLM, entre 1 e {MAX_QUOTA_LLM_TOKENS}; "
            "`null` volta ao padrão da plataforma (RN-16)"
        ),
    )
    quota_storage_bytes: int | None = Field(
        default=None,
        ge=1,
        le=MAX_QUOTA_STORAGE_BYTES,
        strict=True,
        description=(
            "Cota de armazenamento, em bytes (mesma unidade de `usage.storage_bytes`), "
            f"entre 1 e {MAX_QUOTA_STORAGE_BYTES} (100 TiB); `null` volta ao padrão da "
            "plataforma (RN-16)"
        ),
    )


# Campos de cota do PATCH e a métrica que cada um limita (BE-20).
_QUOTA_FIELDS: dict[str, UsageMetric] = {
    "quota_transcription_minutes": UsageMetric.TRANSCRIPTION_SECONDS,
    "quota_llm_tokens": UsageMetric.LLM_TOKENS,
    "quota_storage_bytes": UsageMetric.STORAGE_BYTES,
}


def _scoped_institution(session: Session, institution_id: str) -> InstitutionModel:
    if session.get_bind().dialect.name == "postgresql":
        session.execute(
            text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
            {"institution_id": institution_id},
        )
    institution = session.get(InstitutionModel, institution_id)
    if institution is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Instituição não encontrada",
        )
    return institution


def create_institution_profile_router(session_factory: sessionmaker[Session]) -> APIRouter:
    """Consulta e edição dos dados cadastrais da própria instituição (BE-26, RF-01)."""
    router = APIRouter(prefix="/api/v1/institution", tags=["identity"])

    @router.get(
        "",
        response_model=InstitutionDetailResponse,
        summary="Consulta os dados da instituição do usuário autenticado",
    )
    def get_institution(
        current_user: UserModel = Depends(get_current_user),
        quotas: QuotaService = Depends(get_quota_service),
    ) -> InstitutionDetailResponse:
        with session_factory() as session:
            institution = _scoped_institution(session, current_user.institution_id)
            return _detail(session, institution, quotas)

    @router.patch(
        "",
        response_model=InstitutionDetailResponse,
        summary=(
            "Atualiza nome, e-mail, telefone, endereço, prazo de retenção e cotas da "
            "instituição (CNPJ e tipo imutáveis)"
        ),
    )
    def update_institution(
        payload: InstitutionProfileUpdate,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
        quotas: QuotaService = Depends(get_quota_service),
    ) -> InstitutionDetailResponse:
        if current_user.role.strip().upper() != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Somente administradores podem alterar os dados da instituição",
            )
        fields = payload.model_dump(exclude_unset=True)
        retention_requested = "retention_days" in fields
        retention_days = fields.pop("retention_days", None)
        # `null` numa cota é permitido: volta ao padrão global (DOCFLOW_QUOTA_*).
        quotas_requested = {
            field: fields.pop(field) for field in list(fields) if field in _QUOTA_FIELDS
        }
        try:
            changes = InstitutionProfileChanges.create(fields)
            if retention_requested:
                if retention_days is None:
                    raise RetentionPolicyError("O prazo de retenção não pode ser vazio")
                validate_retention_days(retention_days)
        except (DomainValidationError, RetentionPolicyError) as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(error),
            ) from error

        with session_factory() as session:
            institution = _scoped_institution(session, current_user.institution_id)
            current = {field: getattr(institution, field) for field in INSTITUTION_PROFILE_FIELDS}
            diff: dict[str, dict[str, Any]] = dict(changes.diff(current))
            if retention_requested and institution.retention_days != retention_days:
                diff["retention_days"] = {"from": institution.retention_days, "to": retention_days}
            for field, value in quotas_requested.items():
                if getattr(institution, field) != value:
                    diff[field] = {"from": getattr(institution, field), "to": value}
            if diff:
                for field, change in diff.items():
                    setattr(institution, field, change["to"])
                changed_metrics = [_QUOTA_FIELDS[field] for field in diff if field in _QUOTA_FIELDS]
                if changed_metrics:
                    quotas.release_alerts_for_new_limits(session, institution, changed_metrics)
                session.add(
                    AuditLogModel(
                        institution_id=current_user.institution_id,
                        user_id=current_user.id,
                        action=AuditAction.INSTITUTION_UPDATE.value,
                        resource_type="institution",
                        resource_id=institution.id,
                        details={"changes": diff},
                        ip_address=request.client.host if request.client else None,
                    )
                )
                session.commit()
                session.refresh(institution)
                _scoped_institution(session, current_user.institution_id)
            return _detail(session, institution, quotas)

    return router


def create_institutions_router(session_factory: sessionmaker[Session]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/institutions", tags=["identity"])

    @router.post(
        "/register",
        response_model=RegistrationResponse,
        status_code=status.HTTP_201_CREATED,
        summary="Cadastra uma instituição e seu primeiro administrador",
    )
    async def register_institution(payload: RegistrationRequest) -> RegistrationResponse:
        with session_factory() as session:
            repository = SqlAlchemyRegistrationRepository(session)
            register = RegisterInstitution(repository)
            return _register(payload, register)

    @router.patch(
        "/ai-processing-consent",
        response_model=AIProcessingConsentResponse,
        summary="Atualiza o consentimento institucional para processamento por IA",
    )
    def update_ai_processing_consent(
        payload: AIProcessingConsentUpdate,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> AIProcessingConsentResponse:
        if current_user.role.strip().upper() != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Somente administradores podem alterar o consentimento da instituição",
            )
        with session_factory() as session:
            if session.get_bind().dialect.name == "postgresql":
                session.execute(
                    text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
                    {"institution_id": current_user.institution_id},
                )
            institution = session.get(InstitutionModel, current_user.institution_id)
            if institution is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Instituição não encontrada",
                )
            if institution.ai_processing_enabled != payload.enabled:
                institution.ai_processing_enabled = payload.enabled
                session.add(
                    AuditLogModel(
                        institution_id=current_user.institution_id,
                        user_id=current_user.id,
                        action="institution.ai_processing_consent_changed",
                        resource_type="institution",
                        resource_id=institution.id,
                        details={"enabled": payload.enabled},
                        ip_address=request.client.host if request.client else None,
                    )
                )
                session.commit()
            return AIProcessingConsentResponse(
                institution_id=UUID(institution.id),
                enabled=institution.ai_processing_enabled,
            )

    @router.get(
        "/document-approval-policy",
        response_model=DocumentApprovalPolicyResponse,
        summary="Consulta a política institucional de autoaprovação",
    )
    def get_document_approval_policy(
        current_user: UserModel = Depends(get_current_user),
    ) -> DocumentApprovalPolicyResponse:
        with session_factory() as session:
            if session.get_bind().dialect.name == "postgresql":
                session.execute(
                    text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
                    {"institution_id": current_user.institution_id},
                )
            institution = session.get(InstitutionModel, current_user.institution_id)
            if institution is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Instituição não encontrada",
                )
            return DocumentApprovalPolicyResponse(
                institution_id=UUID(institution.id),
                allow_author_self_approval=institution.allow_author_self_approval,
            )

    @router.patch(
        "/document-approval-policy",
        response_model=DocumentApprovalPolicyResponse,
        summary="Configura se o autor pode aprovar o próprio documento",
    )
    def update_document_approval_policy(
        payload: DocumentApprovalPolicyUpdate,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> DocumentApprovalPolicyResponse:
        if current_user.role.strip().upper() != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Somente administradores podem alterar a política de aprovação",
            )
        with session_factory() as session:
            if session.get_bind().dialect.name == "postgresql":
                session.execute(
                    text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
                    {"institution_id": current_user.institution_id},
                )
            institution = session.get(InstitutionModel, current_user.institution_id)
            if institution is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Instituição não encontrada",
                )
            if institution.allow_author_self_approval != payload.allow_author_self_approval:
                institution.allow_author_self_approval = payload.allow_author_self_approval
                session.add(
                    AuditLogModel(
                        institution_id=current_user.institution_id,
                        user_id=current_user.id,
                        action="institution.document_approval_policy_changed",
                        resource_type="institution",
                        resource_id=institution.id,
                        details={"allow_author_self_approval": payload.allow_author_self_approval},
                        ip_address=request.client.host if request.client else None,
                    )
                )
                session.commit()
            return DocumentApprovalPolicyResponse(
                institution_id=UUID(institution.id),
                allow_author_self_approval=institution.allow_author_self_approval,
            )

    def _register(
        payload: RegistrationRequest, use_case: RegisterInstitution
    ) -> RegistrationResponse:
        try:
            registration = use_case.execute(
                institution_name=payload.institution.name,
                institution_type=payload.institution.institution_type,
                cnpj=payload.institution.cnpj,
                institution_email=payload.institution.email,
                phone=payload.institution.phone,
                address=payload.institution.address,
                administrator_name=payload.administrator.name,
                administrator_email=payload.administrator.email,
                password=payload.administrator.password,
            )
        except RegistrationConflictError as error:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
        except DomainValidationError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(error),
            ) from error

        return RegistrationResponse(
            institution=InstitutionResponse.model_validate(registration.institution),
            administrator=AdministratorResponse.model_validate(registration.administrator),
        )

    return router
