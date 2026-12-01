"""Dependências de autorização reutilizáveis (RF-04, RN-03).

Uso:

    @router.get("", dependencies=[Depends(require_role(Role.ADMIN))])
    def handler(current_user: UserModel = Depends(require_permission(Permission.VIEW_AUDIT))):
        ...

O perfil é lido do usuário carregado do banco por `get_current_user`, e não do JWT, para que
rebaixamentos e inativações tenham efeito imediato mesmo com um access token ainda válido.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, status

from docflow.api.routers.auth import get_current_user
from docflow.domain.users import Permission, Role, has_permission
from docflow.infra.database.models import UserModel

CurrentUserDependency = Callable[[UserModel], UserModel]


def _forbidden() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Perfil sem permissão para esta operação.",
    )


def require_role(*roles: Role) -> CurrentUserDependency:
    if not roles:
        raise ValueError("Informe ao menos um perfil")
    allowed = frozenset(role.value for role in roles)

    def dependency(current_user: UserModel = Depends(get_current_user)) -> UserModel:
        if current_user.role.strip().upper() not in allowed:
            raise _forbidden()
        return current_user

    return dependency


def require_permission(permission: Permission) -> CurrentUserDependency:
    def dependency(current_user: UserModel = Depends(get_current_user)) -> UserModel:
        if not has_permission(current_user.role, permission):
            raise _forbidden()
        return current_user

    return dependency
