"""Gestão de usuários da instituição pelo administrador (`/api/v1/users`, RF-03)."""

from __future__ import annotations

from datetime import datetime
from math import ceil
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from docflow.api.authorization import require_permission
from docflow.api.routers.auth import get_session_store
from docflow.api.schemas import APIRequestModel
from docflow.application.audit import AuditService
from docflow.application.email_service import EmailNotificationService
from docflow.application.users import UserManagementService
from docflow.core.config import Settings, get_settings
from docflow.domain.users import (
    LastAdministratorError,
    NewUser,
    Permission,
    Role,
    User,
    UserChanges,
    UserConflictError,
    UserNotFoundError,
    UserQuery,
    UserSortField,
    UserStatus,
    UserValidationError,
)
from docflow.infra.auth.hasher import default_hasher
from docflow.infra.auth.redis_session import RedisSessionStore
from docflow.infra.database.audit_repository import AuditLogRepository
from docflow.infra.database.models import UserModel
from docflow.infra.database.session import get_db_session
from docflow.infra.email.smtp import SMTPEmailSender
from docflow.infra.users import SqlAlchemyUserRepository

router = APIRouter(prefix="/users", tags=["users"])

require_user_manager = require_permission(Permission.MANAGE_USERS)


# =============================================================================
# Schemas
# =============================================================================


class UserResponse(BaseModel):
    id: UUID
    institution_id: UUID
    name: str
    email: str
    role: Role
    status: UserStatus
    created_at: datetime

    @classmethod
    def from_domain(cls, user: User) -> UserResponse:
        return cls(
            id=UUID(user.id),
            institution_id=UUID(user.institution_id),
            name=user.name,
            email=user.email,
            role=user.role,
            status=user.status,
            created_at=user.created_at,
        )


class PaginatedUsersResponse(BaseModel):
    items: list[UserResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class CreateUserRequest(APIRequestModel):
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(description="`ADMIN` ou `EMPLOYEE`")


class UpdateUserRequest(APIRequestModel):
    name: str | None = Field(default=None, max_length=255)
    role: str | None = Field(default=None, description="`ADMIN` ou `EMPLOYEE`")
    status: str | None = Field(default=None, description="`ACTIVE` ou `INACTIVE`")


# =============================================================================
# Dependencies
# =============================================================================


def get_email_service(settings: Settings = Depends(get_settings)) -> EmailNotificationService:
    return EmailNotificationService(sender=SMTPEmailSender(settings))


def get_user_management_service(
    current_user: UserModel = Depends(require_user_manager),
    session: Session = Depends(get_db_session),
    session_store: RedisSessionStore = Depends(get_session_store),
    email_service: EmailNotificationService = Depends(get_email_service),
    settings: Settings = Depends(get_settings),
) -> UserManagementService:
    return UserManagementService(
        repository=SqlAlchemyUserRepository(session),
        audit=AuditService(AuditLogRepository(session, institution_id=current_user.institution_id)),
        hasher=default_hasher,
        token_store=session_store,
        email_service=email_service,
        invitation_base_url=f"{settings.web_base_url}/reset-password",
    )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _unprocessable(error: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))


# =============================================================================
# Endpoints
# =============================================================================


@router.get(
    "",
    response_model=PaginatedUsersResponse,
    summary="Lista usuários da instituição (paginado, filtros por perfil e status)",
)
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=255, description="Busca por nome ou e-mail"),
    sort_by: UserSortField = Query("created_at"),
    sort_order: Literal["asc", "desc"] = Query("desc"),
    role: str | None = Query(None, description="`ADMIN` ou `EMPLOYEE`"),
    status_filter: str | None = Query(None, alias="status", description="`ACTIVE` ou `INACTIVE`"),
    current_user: UserModel = Depends(require_user_manager),
    service: UserManagementService = Depends(get_user_management_service),
) -> PaginatedUsersResponse:
    try:
        query = UserQuery(
            role=Role.parse(role) if role else None,
            status=UserStatus.parse(status_filter) if status_filter else None,
            search=search or None,
            sort_by=sort_by,
            descending=sort_order == "desc",
            page=page,
            page_size=page_size,
        )
    except UserValidationError as error:
        raise _unprocessable(error) from error

    users, total = service.list_users(current_user.institution_id, query)
    return PaginatedUsersResponse(
        items=[UserResponse.from_domain(user) for user in users],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=ceil(total / page_size) if total else 0,
    )


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cria um usuário na instituição e envia convite para definir a senha",
)
async def create_user(
    payload: CreateUserRequest,
    request: Request,
    current_user: UserModel = Depends(require_user_manager),
    service: UserManagementService = Depends(get_user_management_service),
) -> UserResponse:
    try:
        user = await service.create_user(
            institution_id=current_user.institution_id,
            actor_id=current_user.id,
            data=NewUser.create(name=payload.name, email=payload.email, role=payload.role),
            ip_address=_client_ip(request),
        )
    except UserValidationError as error:
        raise _unprocessable(error) from error
    except UserConflictError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    return UserResponse.from_domain(user)


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    summary="Edita nome, perfil ou status de um usuário (preserva o último administrador)",
)
def update_user(
    user_id: UUID,
    payload: UpdateUserRequest,
    request: Request,
    current_user: UserModel = Depends(require_user_manager),
    service: UserManagementService = Depends(get_user_management_service),
) -> UserResponse:
    try:
        user = service.update_user(
            institution_id=current_user.institution_id,
            actor_id=current_user.id,
            user_id=str(user_id),
            changes=UserChanges.create(name=payload.name, role=payload.role, status=payload.status),
            ip_address=_client_ip(request),
        )
    except UserNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except (UserValidationError, LastAdministratorError) as error:
        raise _unprocessable(error) from error
    return UserResponse.from_domain(user)
