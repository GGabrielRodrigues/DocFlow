from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.api.schemas import APIRequestModel
from docflow.application.identity import RegisterInstitution
from docflow.domain.audit import AuditAction
from docflow.domain.identity import (
    INSTITUTION_PROFILE_FIELDS,
    DomainValidationError,
    InstitutionProfileChanges,
    RegistrationConflictError,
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
    created_at: datetime


class InstitutionProfileUpdate(APIRequestModel):
    """Campos editáveis pelo administrador; CNPJ e tipo são imutáveis (campos extras geram 422)."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50, description="Vazio ou `null` limpa")
    address: str | None = Field(default=None, max_length=500, description="Vazio ou `null` limpa")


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
    ) -> InstitutionDetailResponse:
        with session_factory() as session:
            institution = _scoped_institution(session, current_user.institution_id)
            return InstitutionDetailResponse.model_validate(institution)

    @router.patch(
        "",
        response_model=InstitutionDetailResponse,
        summary="Atualiza nome, e-mail, telefone e endereço da instituição (CNPJ e tipo imutáveis)",
    )
    def update_institution(
        payload: InstitutionProfileUpdate,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> InstitutionDetailResponse:
        if current_user.role.strip().upper() != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Somente administradores podem alterar os dados da instituição",
            )
        try:
            changes = InstitutionProfileChanges.create(payload.model_dump(exclude_unset=True))
        except DomainValidationError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(error),
            ) from error

        with session_factory() as session:
            institution = _scoped_institution(session, current_user.institution_id)
            current = {field: getattr(institution, field) for field in INSTITUTION_PROFILE_FIELDS}
            diff = changes.diff(current)
            if diff:
                for field, change in diff.items():
                    setattr(institution, field, change["to"])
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
            return InstitutionDetailResponse.model_validate(institution)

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
