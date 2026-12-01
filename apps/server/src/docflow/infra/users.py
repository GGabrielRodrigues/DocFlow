from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from docflow.application.users import UserRepository
from docflow.domain.users import (
    NewUser,
    Role,
    User,
    UserConflictError,
    UserQuery,
    UserStatus,
)
from docflow.infra.database.models import InstitutionModel, UserModel


def _to_domain(model: UserModel) -> User:
    return User(
        id=model.id,
        institution_id=model.institution_id,
        name=model.name,
        email=model.email,
        role=Role.parse(model.role),
        status=UserStatus.parse(model.status),
        created_at=model.created_at,
    )


class SqlAlchemyUserRepository(UserRepository):
    """Repositório de usuários sempre restrito à instituição informada (RN-01)."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self, institution_id: str, query: UserQuery) -> tuple[list[User], int]:
        stmt = select(UserModel).where(UserModel.institution_id == institution_id)
        if query.role is not None:
            stmt = stmt.where(UserModel.role == query.role.value)
        if query.status is not None:
            stmt = stmt.where(UserModel.status == query.status.value)
        if query.search:
            pattern = f"%{query.search.strip()}%"
            stmt = stmt.where(or_(UserModel.name.ilike(pattern), UserModel.email.ilike(pattern)))

        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        column = getattr(UserModel, query.sort_by)
        ordering = column.desc() if query.descending else column.asc()
        rows = self.session.scalars(
            stmt.order_by(ordering, UserModel.id).offset(query.offset).limit(query.page_size)
        ).all()
        return [_to_domain(row) for row in rows], total

    def get(self, institution_id: str, user_id: str) -> User | None:
        model = self._get_model(institution_id, user_id)
        return _to_domain(model) if model is not None else None

    def email_exists(self, email: str) -> bool:
        return self.session.scalar(select(UserModel.id).where(UserModel.email == email)) is not None

    def add(self, institution_id: str, user: NewUser, password_hash: str) -> User:
        model = UserModel(
            institution_id=institution_id,
            name=user.name,
            email=user.email,
            password_hash=password_hash,
            role=user.role.value,
            status=user.status.value,
        )
        self.session.add(model)
        self._flush()
        return _to_domain(model)

    def update(self, user: User) -> User:
        model = self._get_model(user.institution_id, user.id)
        if model is None:
            raise LookupError(user.id)
        model.name = user.name
        model.role = user.role.value
        model.status = user.status.value
        self._flush()
        return _to_domain(model)

    def count_active_admins_for_update(self, institution_id: str) -> int:
        # Bloqueia as linhas dos administradores ativos (FOR UPDATE no PostgreSQL) para que
        # duas requisições simultâneas não consigam inativar os dois últimos administradores.
        ids = self.session.scalars(
            select(UserModel.id)
            .where(
                UserModel.institution_id == institution_id,
                UserModel.role == Role.ADMIN.value,
                UserModel.status == UserStatus.ACTIVE.value,
            )
            .with_for_update()
        ).all()
        return len(ids)

    def institution_name(self, institution_id: str) -> str:
        name = self.session.scalar(
            select(InstitutionModel.name).where(InstitutionModel.id == institution_id)
        )
        return name or ""

    def commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise UserConflictError("E-mail já cadastrado") from error

    def _get_model(self, institution_id: str, user_id: str) -> UserModel | None:
        return self.session.scalar(
            select(UserModel).where(
                UserModel.id == user_id, UserModel.institution_id == institution_id
            )
        )

    def _flush(self) -> None:
        try:
            self.session.flush()
        except IntegrityError as error:
            self.session.rollback()
            raise UserConflictError("E-mail já cadastrado") from error
