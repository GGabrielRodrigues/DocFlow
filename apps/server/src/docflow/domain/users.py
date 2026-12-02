"""Gestão de usuários e autorização por perfil (RF-03, RF-04, RN-02, RN-03, RN-04)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Literal

from docflow.domain.identity import DomainValidationError


class UserValidationError(DomainValidationError):
    """Dados de usuário inválidos."""


class UserNotFoundError(LookupError):
    """Usuário inexistente ou pertencente a outra instituição."""


class UserConflictError(ValueError):
    """E-mail de usuário já cadastrado."""


class LastAdministratorError(ValueError):
    """A operação deixaria a instituição sem administrador ativo (RN-02)."""


class Role(StrEnum):
    ADMIN = "ADMIN"
    EMPLOYEE = "EMPLOYEE"

    @classmethod
    def parse(cls, value: str) -> Role:
        try:
            return cls(value.strip().upper())
        except ValueError as error:
            raise UserValidationError(f"Perfil inválido: {value!r}") from error


class UserStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"

    @classmethod
    def parse(cls, value: str) -> UserStatus:
        try:
            return cls(value.strip().upper())
        except ValueError as error:
            raise UserValidationError(f"Status inválido: {value!r}") from error


class Permission(StrEnum):
    """Capacidades verificáveis por `require_permission` (contrato da API, seção 2.3)."""

    MANAGE_USERS = "users:manage"
    MANAGE_INSTITUTION = "institution:manage"
    MANAGE_TEMPLATES = "templates:manage"
    VIEW_AUDIT = "audit:view"
    UPLOAD_MEDIA = "media:upload"
    COMPRESS_MEDIA = "media:compress"
    TRANSCRIBE = "transcriptions:create"
    GENERATE_DOCUMENTS = "documents:generate"
    VALIDATE_OWN_DOCUMENTS = "documents:validate-own"
    VALIDATE_ANY_DOCUMENT = "documents:validate-any"
    MANAGE_DATA_SUBJECT_REQUESTS = "lgpd:data-subject-requests"


_EMPLOYEE_PERMISSIONS = frozenset(
    {
        Permission.UPLOAD_MEDIA,
        Permission.COMPRESS_MEDIA,
        Permission.TRANSCRIBE,
        Permission.GENERATE_DOCUMENTS,
        Permission.VALIDATE_OWN_DOCUMENTS,
    }
)

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: frozenset(Permission),
    Role.EMPLOYEE: _EMPLOYEE_PERMISSIONS,
}


def has_permission(role: str, permission: Permission) -> bool:
    try:
        parsed = Role(role.strip().upper())
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS[parsed]


def _normalize_name(value: str) -> str:
    name = value.strip()
    if not name:
        raise UserValidationError("Nome do usuário é obrigatório")
    if len(name) > 255:
        raise UserValidationError("Nome do usuário deve ter no máximo 255 caracteres")
    return name


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if len(email) > 320 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise UserValidationError("E-mail inválido")
    return email


@dataclass(frozen=True, slots=True)
class User:
    id: str
    institution_id: str
    name: str
    email: str
    role: Role
    status: UserStatus
    created_at: datetime

    @property
    def is_active_admin(self) -> bool:
        return self.role is Role.ADMIN and self.status is UserStatus.ACTIVE


UserSortField = Literal["created_at", "name", "email", "role", "status"]


@dataclass(frozen=True, slots=True)
class UserQuery:
    role: Role | None = None
    status: UserStatus | None = None
    search: str | None = None
    sort_by: UserSortField = "created_at"
    descending: bool = True
    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


@dataclass(frozen=True, slots=True)
class NewUser:
    name: str
    email: str
    role: Role
    status: UserStatus = UserStatus.ACTIVE

    @classmethod
    def create(cls, *, name: str, email: str, role: str) -> NewUser:
        return cls(
            name=_normalize_name(name),
            email=normalize_email(email),
            role=Role.parse(role),
        )


@dataclass(frozen=True, slots=True)
class UserChanges:
    name: str | None = None
    role: Role | None = None
    status: UserStatus | None = None

    @classmethod
    def create(
        cls,
        *,
        name: str | None = None,
        role: str | None = None,
        status: str | None = None,
    ) -> UserChanges:
        return cls(
            name=_normalize_name(name) if name is not None else None,
            role=Role.parse(role) if role is not None else None,
            status=UserStatus.parse(status) if status is not None else None,
        )

    @property
    def is_empty(self) -> bool:
        return self.name is None and self.role is None and self.status is None


def ensure_institution_keeps_admin(
    *,
    current_role: Role,
    current_status: UserStatus,
    new_role: Role,
    new_status: UserStatus,
    active_admin_count: int,
) -> None:
    """RN-02: o último administrador ativo não pode ser inativado nem rebaixado."""
    was_active_admin = current_role is Role.ADMIN and current_status is UserStatus.ACTIVE
    stays_active_admin = new_role is Role.ADMIN and new_status is UserStatus.ACTIVE
    if was_active_admin and not stays_active_admin and active_admin_count <= 1:
        raise LastAdministratorError("A instituição deve manter ao menos um administrador ativo")
