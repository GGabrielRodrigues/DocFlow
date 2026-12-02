from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol
from uuid import uuid4


class AuditAction(StrEnum):
    # Valores legados: nenhum caso de uso grava `login`, `logout`, `upload` nem `delete`
    # (substituídos pelos eventos `auth.*` e `media.*` abaixo). Ficam no enum para não
    # quebrar leituras e filtros de registros antigos.
    LOGIN = "login"
    LOGOUT = "logout"
    UPLOAD = "upload"
    DOC_CREATE = "doc_create"
    DOC_EDIT = "doc_edit"
    APPROVE = "approve"
    RETURN = "return"
    EXPORT = "export"
    DELETE = "delete"
    USER_CREATE = "user_create"
    USER_UPDATE = "user_update"
    INSTITUTION_UPDATE = "institution_update"
    # Eventos no padrão `recurso.acao`, como `document.*`, `transcript.*` e `institution.*`.
    AUTH_LOGIN_SUCCEEDED = "auth.login_succeeded"
    AUTH_LOGIN_FAILED = "auth.login_failed"
    AUTH_LOGGED_OUT = "auth.logged_out"
    MEDIA_UPLOADED = "media.uploaded"
    MEDIA_DELETED = "media.deleted"
    # Rotina de retenção (BE-21, RN-14): mídia expirada removida sem ação de usuário.
    MEDIA_EXPIRED = "media.expired"
    # Solicitações de titular atendidas pelo administrador (BE-21, RF-31).
    LGPD_DATA_SUBJECT_EXPORTED = "lgpd.data_subject_exported"
    LGPD_DATA_SUBJECT_DELETED = "lgpd.data_subject_deleted"


class AuditResourceType(StrEnum):
    """`resource_type` dos eventos de autenticação e mídia (BE-29) e de titulares (BE-21)."""

    AUTH = "auth"
    MEDIA = "media"
    USER = "user"


class AuditLogImmutableError(Exception):
    """Exceção levantada ao tentar alterar ou excluir um registro de auditoria."""

    pass


@dataclass(frozen=True)
class AuditLog:
    institution_id: str
    action: str
    resource_type: str
    id: str = field(default_factory=lambda: str(uuid4()))
    user_id: str | None = None
    resource_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)
    ip_address: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not self.institution_id or not self.institution_id.strip():
            raise ValueError("institution_id é obrigatório")
        if not self.action or not self.action.strip():
            raise ValueError("action é obrigatória")
        if not self.resource_type or not self.resource_type.strip():
            raise ValueError("resource_type é obrigatório")


@dataclass(frozen=True)
class AuditLogFilter:
    action: str | None = None
    resource_type: str | None = None
    user_id: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None


class AuditLogRepositoryProtocol(Protocol):
    def record(self, audit_log: AuditLog) -> AuditLog: ...

    def get_by_id(self, log_id: str) -> AuditLog | None: ...

    def list(
        self,
        filter_params: AuditLogFilter | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AuditLog], int]: ...
