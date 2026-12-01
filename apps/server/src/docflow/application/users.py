"""Casos de uso de gestão de usuários pelo administrador (RF-03, RN-02, RN-03, RN-04)."""

from __future__ import annotations

import logging
import secrets
from dataclasses import replace
from typing import Any, Protocol

from docflow.application.audit import AuditService
from docflow.application.email_service import EmailNotificationService
from docflow.domain.audit import AuditAction
from docflow.domain.users import (
    NewUser,
    Role,
    User,
    UserChanges,
    UserConflictError,
    UserNotFoundError,
    UserQuery,
    UserValidationError,
    ensure_institution_keeps_admin,
)

logger = logging.getLogger("docflow.users.service")

INVITATION_TTL_HOURS = 48
ROLE_LABELS = {Role.ADMIN: "Administrador", Role.EMPLOYEE: "Funcionário"}


class UserRepository(Protocol):
    def list(self, institution_id: str, query: UserQuery) -> tuple[list[User], int]: ...

    def get(self, institution_id: str, user_id: str) -> User | None: ...

    def email_exists(self, email: str) -> bool: ...

    def add(self, institution_id: str, user: NewUser, password_hash: str) -> User: ...

    def update(self, user: User) -> User: ...

    def count_active_admins_for_update(self, institution_id: str) -> int: ...

    def institution_name(self, institution_id: str) -> str: ...

    def commit(self) -> None: ...


class InvitationTokenStore(Protocol):
    def store_password_reset_token(
        self, token: str, data: dict[str, Any], ttl_seconds: int = 3600
    ) -> None: ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...


class UserManagementService:
    def __init__(
        self,
        *,
        repository: UserRepository,
        audit: AuditService,
        hasher: PasswordHasher,
        token_store: InvitationTokenStore,
        email_service: EmailNotificationService | None = None,
        invitation_base_url: str = "/reset-password",
    ) -> None:
        self.repository = repository
        self.audit = audit
        self.hasher = hasher
        self.token_store = token_store
        self.email_service = email_service
        self.invitation_base_url = invitation_base_url

    def list_users(self, institution_id: str, query: UserQuery) -> tuple[list[User], int]:
        return self.repository.list(institution_id, query)

    async def create_user(
        self,
        *,
        institution_id: str,
        actor_id: str,
        data: NewUser,
        ip_address: str | None = None,
    ) -> User:
        # O login localiza o usuário apenas pelo e-mail, então ele precisa ser único globalmente.
        if self.repository.email_exists(data.email):
            raise UserConflictError("E-mail já cadastrado")

        # Senha aleatória descartada: o acesso só é liberado quando o convidado define a sua.
        unusable_hash = self.hasher.hash(secrets.token_urlsafe(32))
        user = self.repository.add(institution_id, data, unusable_hash)
        self.audit.record_event(
            institution_id=institution_id,
            action=AuditAction.USER_CREATE,
            resource_type="user",
            user_id=actor_id,
            resource_id=user.id,
            details={"email": user.email, "role": user.role.value},
            ip_address=ip_address,
        )
        self.repository.commit()
        await self._send_invitation(user)
        return user

    def update_user(
        self,
        *,
        institution_id: str,
        actor_id: str,
        user_id: str,
        changes: UserChanges,
        ip_address: str | None = None,
    ) -> User:
        if changes.is_empty:
            raise UserValidationError("Informe ao menos um campo para alterar")

        user = self.repository.get(institution_id, user_id)
        if user is None:
            raise UserNotFoundError("Usuário não encontrado")

        updated = replace(
            user,
            name=changes.name if changes.name is not None else user.name,
            role=changes.role if changes.role is not None else user.role,
            status=changes.status if changes.status is not None else user.status,
        )
        if user.is_active_admin and not updated.is_active_admin:
            ensure_institution_keeps_admin(
                current_role=user.role,
                current_status=user.status,
                new_role=updated.role,
                new_status=updated.status,
                active_admin_count=self.repository.count_active_admins_for_update(institution_id),
            )

        diff = {
            field: {"from": str(getattr(user, field)), "to": str(getattr(updated, field))}
            for field in ("name", "role", "status")
            if getattr(user, field) != getattr(updated, field)
        }
        if not diff:
            return user

        saved = self.repository.update(updated)
        self.audit.record_event(
            institution_id=institution_id,
            action=AuditAction.USER_UPDATE,
            resource_type="user",
            user_id=actor_id,
            resource_id=user.id,
            details={"changes": diff},
            ip_address=ip_address,
        )
        self.repository.commit()
        return saved

    async def _send_invitation(self, user: User) -> None:
        token = secrets.token_urlsafe(32)
        self.token_store.store_password_reset_token(
            token,
            {"user_id": user.id, "email": user.email, "purpose": "invitation"},
            ttl_seconds=INVITATION_TTL_HOURS * 3600,
        )
        if self.email_service is None:
            return
        try:
            await self.email_service.send_user_invitation(
                recipient_email=user.email,
                user_name=user.name,
                institution_name=self.repository.institution_name(user.institution_id),
                invite_url=f"{self.invitation_base_url}?token={token}",
                role=ROLE_LABELS[user.role],
                expires_in_hours=INVITATION_TTL_HOURS,
            )
        except Exception:
            # O usuário já foi criado; o administrador pode reenviar o acesso via "esqueci a senha".
            logger.exception("Falha ao enviar convite para o usuário %s", user.id)
