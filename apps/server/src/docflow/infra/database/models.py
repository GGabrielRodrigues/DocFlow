from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, declared_attr, mapped_column

from docflow.domain.audit import AuditLog, AuditLogImmutableError
from docflow.domain.transcription import TranscriptEditImmutableError

Id = Annotated[str, mapped_column(String(36), primary_key=True)]


class Base(DeclarativeBase):
    pass


class InstitutionModel(Base):
    __tablename__ = "institutions"
    __table_args__ = (UniqueConstraint("cnpj", name="uq_institutions_cnpj"),)

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    institution_type: Mapped[str] = mapped_column(String(50), nullable=False)
    cnpj: Mapped[str] = mapped_column(String(14), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50))
    address: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


class TenantScopedMixin:
    @declared_attr
    def institution_id(cls) -> Mapped[str]:
        return mapped_column(
            String(36),
            ForeignKey("institutions.id"),
            nullable=False,
            index=True,
        )


class UserModel(TenantScopedMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("institution_id", "email", name="uq_users_institution_email"),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


class MediaModel(TenantScopedMixin, Base):
    __tablename__ = "media"

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    author_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=True,
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    declared_duration_seconds: Mapped[int] = mapped_column(nullable=False)
    storage_bucket: Mapped[str] = mapped_column(String(63), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    multipart_upload_id: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False,
    )


class MediaShareModel(Base):
    __tablename__ = "media_shares"
    __table_args__ = (UniqueConstraint("media_id", "user_id", name="uq_media_share"),)

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    media_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("media.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


class JobModel(TenantScopedMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint(
            "institution_id",
            "idempotency_key",
            name="uq_jobs_institution_idempotency",
        ),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    requested_by_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class TranscriptModel(TenantScopedMixin, Base):
    __tablename__ = "transcripts"

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    media_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("media.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    language: Mapped[str] = mapped_column(String(20), default="pt-BR", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class SpeakerModel(TenantScopedMixin, Base):
    __tablename__ = "speakers"

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    transcript_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("transcripts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    merged_into_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("speakers.id"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


class TranscriptSegmentModel(TenantScopedMixin, Base):
    __tablename__ = "transcript_segments"
    __table_args__ = (
        CheckConstraint("start_ms >= 0", name="ck_transcript_segments_start_nonnegative"),
        CheckConstraint("end_ms > start_ms", name="ck_transcript_segments_end_after_start"),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_transcript_segments_confidence_range",
        ),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    transcript_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("transcripts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    speaker_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("speakers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(String(10000), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class TranscriptEditModel(TenantScopedMixin, Base):
    __tablename__ = "transcript_edits"
    __table_args__ = (
        UniqueConstraint(
            "transcript_id",
            "version",
            name="uq_transcript_edits_transcript_version",
        ),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    transcript_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("transcripts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    editor_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


class AuditLogModel(TenantScopedMixin, Base):
    __tablename__ = "audit_logs"

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    user_id: Mapped[str | None] = mapped_column(
        String(36),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )
    resource_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )
    resource_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        index=True,
    )
    details: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    ip_address: Mapped[str | None] = mapped_column(
        String(45),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        index=True,
    )

    def to_domain(self) -> AuditLog:
        return AuditLog(
            id=self.id,
            institution_id=self.institution_id,
            user_id=self.user_id,
            action=self.action,
            resource_type=self.resource_type,
            resource_id=self.resource_id,
            details=self.details,
            ip_address=self.ip_address,
            created_at=self.created_at,
        )

    @classmethod
    def from_domain(cls, entity: AuditLog) -> "AuditLogModel":
        return cls(
            id=entity.id,
            institution_id=entity.institution_id,
            user_id=entity.user_id,
            action=str(entity.action),
            resource_type=entity.resource_type,
            resource_id=entity.resource_id,
            details=dict(entity.details),
            ip_address=entity.ip_address,
            created_at=entity.created_at,
        )


@event.listens_for(TranscriptEditModel, "before_update")
def _prevent_transcript_edit_update(mapper: Any, connection: Any, target: Any) -> None:
    raise TranscriptEditImmutableError(
        "O histórico de edições de transcrição é append-only."
    )


@event.listens_for(TranscriptEditModel, "before_delete")
def _prevent_transcript_edit_delete(mapper: Any, connection: Any, target: Any) -> None:
    raise TranscriptEditImmutableError(
        "O histórico de edições de transcrição é append-only."
    )


@event.listens_for(AuditLogModel, "before_update")
def _prevent_audit_log_update(mapper: Any, connection: Any, target: Any) -> None:
    raise AuditLogImmutableError(
        "Registros de auditoria são append-only e não podem ser alterados."
    )


@event.listens_for(AuditLogModel, "before_delete")
def _prevent_audit_log_delete(mapper: Any, connection: Any, target: Any) -> None:
    raise AuditLogImmutableError(
        "Registros de auditoria são append-only e não podem ser excluídos."
    )


@event.listens_for(Session, "do_orm_execute")
def _prevent_audit_log_bulk_mutation(orm_execute_state: Any) -> None:
    if orm_execute_state.is_delete or orm_execute_state.is_update:
        for bind_mapper in orm_execute_state.all_mappers:
            if issubclass(bind_mapper.class_, AuditLogModel):
                raise AuditLogImmutableError(
                    "Operações em lote de alteração ou exclusão em AuditLog são proibidas (append-only)."
                )
            if issubclass(bind_mapper.class_, TranscriptEditModel):
                raise TranscriptEditImmutableError(
                    "Operações em lote de alteração ou exclusão no histórico de transcrições são proibidas."
                )
