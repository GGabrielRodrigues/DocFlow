from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    event,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, declared_attr, mapped_column

from docflow.domain.audit import AuditLog, AuditLogImmutableError
from docflow.domain.documents import DocumentVersionImmutableError
from docflow.domain.lgpd import DEFAULT_RETENTION_DAYS
from docflow.domain.templates import (
    SYSTEM_DEFAULT_TEMPLATES,
    TemplateVersionImmutableError,
)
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
    ai_processing_enabled: Mapped[bool] = mapped_column(default=False, nullable=False)
    allow_author_self_approval: Mapped[bool] = mapped_column(default=False, nullable=False)
    # Cotas (BE-20): NULL usa o padrão global das configurações (DOCFLOW_QUOTA_*).
    quota_transcription_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quota_llm_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    quota_storage_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # Prazo de retenção de mídias e transcrições em dias (RN-14, BE-21).
    retention_days: Mapped[int] = mapped_column(
        Integer,
        default=DEFAULT_RETENTION_DAYS,
        server_default=str(DEFAULT_RETENTION_DAYS),
        nullable=False,
    )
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
    # Preenchido quando os dados pessoais do usuário são anonimizados a pedido do titular (RF-31).
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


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
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    declared_duration_seconds: Mapped[int] = mapped_column(nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    audio_codec: Mapped[str | None] = mapped_column(String(100), nullable=True)
    video_codec: Mapped[str | None] = mapped_column(String(100), nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_audio: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    validation_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    storage_bucket: Mapped[str] = mapped_column(String(63), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    multipart_upload_id: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    # Mídia gerada por compressão (WK-09) aponta para a original, que nunca é alterada.
    source_media_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("media.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False,
    )


class MediaUploadSessionModel(TenantScopedMixin, Base):
    """Sessão de upload multipart persistida (BE-28): sobrevive a reinícios da API."""

    __tablename__ = "media_upload_sessions"

    # Sem FK para media: a sessão é gravada antes do registro da mídia no init.
    media_id: Mapped[Id]
    author_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    storage_bucket: Mapped[str] = mapped_column(String(63), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    multipart_upload_id: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    declared_duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    total_parts: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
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
    payload: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    # Saída do job ao concluir (ex.: compressão → nova mídia e tamanhos antes/depois).
    result: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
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


class TemplateModel(Base):
    __tablename__ = "templates"
    __table_args__ = (
        CheckConstraint(
            "current_version_number > 0",
            name="ck_templates_current_version_positive",
        ),
        CheckConstraint(
            "(is_system_default = TRUE AND institution_id IS NULL AND system_key IS NOT NULL) "
            "OR (is_system_default = FALSE AND institution_id IS NOT NULL AND system_key IS NULL)",
            name="ck_templates_system_scope",
        ),
        UniqueConstraint("institution_id", "name", name="uq_templates_institution_name"),
        UniqueConstraint("system_key", name="uq_templates_system_key"),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    institution_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("institutions.id"),
        nullable=True,
        index=True,
    )
    system_key: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_by_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_system_default: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False, index=True)
    current_version_number: Mapped[int] = mapped_column(Integer, nullable=False)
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


class TemplateVersionModel(Base):
    __tablename__ = "template_versions"
    __table_args__ = (
        CheckConstraint("version_number > 0", name="ck_template_versions_number_positive"),
        CheckConstraint(
            "body_format IN ('HTML', 'DOCX')",
            name="ck_template_versions_body_format",
        ),
        UniqueConstraint(
            "template_id",
            "version_number",
            name="uq_template_versions_template_number",
        ),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    template_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("templates.id"),
        nullable=False,
        index=True,
    )
    institution_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("institutions.id"),
        nullable=True,
        index=True,
    )
    published_by_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=True,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    fields_schema: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    body_format: Mapped[str] = mapped_column(String(20), nullable=False)
    body_content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


class DocumentModel(TenantScopedMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'IN_VALIDATION', 'APPROVED', 'RETURNED')",
            name="ck_documents_status",
        ),
        CheckConstraint(
            "current_version_number > 0",
            name="ck_documents_current_version_positive",
        ),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    author_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    template_version_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("template_versions.id"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    current_version_number: Mapped[int] = mapped_column(Integer, nullable=False)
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


class DocumentVersionModel(TenantScopedMixin, Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        CheckConstraint("version_number > 0", name="ck_document_versions_number_positive"),
        CheckConstraint(
            "change_type IN "
            "('CREATED', 'EDITED', 'SECTION_REGENERATED', 'RESTORED', 'STATUS_CHANGED')",
            name="ck_document_versions_change_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'IN_VALIDATION', 'APPROVED', 'RETURNED')",
            name="ck_document_versions_status",
        ),
        CheckConstraint(
            "(llm_input_tokens IS NULL OR llm_input_tokens >= 0) AND "
            "(llm_output_tokens IS NULL OR llm_output_tokens >= 0)",
            name="ck_document_versions_llm_tokens_nonnegative",
        ),
        UniqueConstraint(
            "document_id",
            "version_number",
            name="uq_document_versions_document_number",
        ),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    editor_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    sections: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    extracted_fields: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    change_type: Mapped[str] = mapped_column(String(30), nullable=False)
    change_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    restored_from_version_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    llm_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


class UsageRecordModel(TenantScopedMixin, Base):
    """Lançamento de consumo (BE-20): o uso de cada métrica é a soma dos lançamentos.

    Armazenamento usa lançamentos positivos (mídia gravada) e negativos (mídia excluída);
    ``idempotency_key`` evita contar duas vezes o mesmo evento em retentativas.
    """

    __tablename__ = "usage_records"
    __table_args__ = (
        UniqueConstraint(
            "institution_id",
            "idempotency_key",
            name="uq_usage_records_institution_key",
        ),
        Index(
            "ix_usage_records_institution_metric_created",
            "institution_id",
            "metric",
            "created_at",
        ),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    metric: Mapped[str] = mapped_column(String(30), nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )


class QuotaAlertModel(TenantScopedMixin, Base):
    """Aviso de cota já enviado ao administrador (um por métrica, limite e período)."""

    __tablename__ = "quota_alerts"
    __table_args__ = (
        UniqueConstraint(
            "institution_id",
            "metric",
            "period",
            "threshold",
            name="uq_quota_alerts_once_per_period",
        ),
    )

    id: Mapped[Id] = mapped_column(default=lambda: str(uuid4()))
    metric: Mapped[str] = mapped_column(String(30), nullable=False)
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    threshold: Mapped[int] = mapped_column(Integer, nullable=False)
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
    raise TranscriptEditImmutableError("O histórico de edições de transcrição é append-only.")


@event.listens_for(TranscriptEditModel, "before_delete")
def _prevent_transcript_edit_delete(mapper: Any, connection: Any, target: Any) -> None:
    raise TranscriptEditImmutableError("O histórico de edições de transcrição é append-only.")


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


@event.listens_for(TemplateVersionModel, "before_update")
def _prevent_template_version_update(mapper: Any, connection: Any, target: Any) -> None:
    raise TemplateVersionImmutableError("Versões publicadas de modelos são imutáveis.")


@event.listens_for(TemplateVersionModel, "before_delete")
def _prevent_template_version_delete(mapper: Any, connection: Any, target: Any) -> None:
    raise TemplateVersionImmutableError("Versões publicadas de modelos são imutáveis.")


@event.listens_for(DocumentVersionModel, "before_update")
def _prevent_document_version_update(mapper: Any, connection: Any, target: Any) -> None:
    raise DocumentVersionImmutableError("Versões de documentos são imutáveis.")


@event.listens_for(DocumentVersionModel, "before_delete")
def _prevent_document_version_delete(mapper: Any, connection: Any, target: Any) -> None:
    raise DocumentVersionImmutableError("Versões de documentos são imutáveis.")


@event.listens_for(Session, "do_orm_execute")
def _prevent_audit_log_bulk_mutation(orm_execute_state: Any) -> None:
    if orm_execute_state.is_delete or orm_execute_state.is_update:
        for bind_mapper in orm_execute_state.all_mappers:
            if issubclass(bind_mapper.class_, TemplateVersionModel):
                raise TemplateVersionImmutableError("Versões publicadas de modelos são imutáveis.")
            if issubclass(bind_mapper.class_, AuditLogModel):
                raise AuditLogImmutableError(
                    "Operações em lote de alteração ou exclusão em AuditLog são proibidas (append-only)."
                )
            if issubclass(bind_mapper.class_, TranscriptEditModel):
                raise TranscriptEditImmutableError(
                    "Operações em lote de alteração ou exclusão no histórico de transcrições são proibidas."
                )
            if issubclass(bind_mapper.class_, DocumentVersionModel):
                raise DocumentVersionImmutableError("Versões de documentos são imutáveis.")


def seed_system_templates(session_factory: Any) -> None:
    with session_factory() as session:
        for definition in SYSTEM_DEFAULT_TEMPLATES:
            template = session.scalar(
                select(TemplateModel).where(TemplateModel.system_key == definition["system_key"])
            )
            if template is not None:
                continue
            template_id = str(uuid4())
            session.add(
                TemplateModel(
                    id=template_id,
                    institution_id=None,
                    system_key=definition["system_key"],
                    created_by_id=None,
                    name=definition["name"],
                    category=definition["category"],
                    description=definition["description"],
                    is_system_default=True,
                    is_active=True,
                    current_version_number=1,
                )
            )
            session.add(
                TemplateVersionModel(
                    id=str(uuid4()),
                    template_id=template_id,
                    institution_id=None,
                    published_by_id=None,
                    version_number=1,
                    fields_schema=definition["fields_schema"],
                    body_format=definition["body_format"],
                    body_content=str(definition["body_content"]).encode("utf-8"),
                )
            )
        session.commit()


def ensure_sqlite_template_version_triggers(engine: Any) -> None:
    with engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TRIGGER IF NOT EXISTS trg_template_versions_prevent_update
            BEFORE UPDATE ON template_versions
            BEGIN
                SELECT RAISE(ABORT, 'Published template versions are immutable');
            END
            """
        )
        connection.exec_driver_sql(
            """
            CREATE TRIGGER IF NOT EXISTS trg_template_versions_prevent_delete
            BEFORE DELETE ON template_versions
            BEGIN
                SELECT RAISE(ABORT, 'Published template versions are immutable');
            END
            """
        )


def ensure_sqlite_document_version_triggers(engine: Any) -> None:
    with engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TRIGGER IF NOT EXISTS trg_document_versions_prevent_update
            BEFORE UPDATE ON document_versions
            BEGIN
                SELECT RAISE(ABORT, 'Document versions are immutable');
            END
            """
        )
        connection.exec_driver_sql(
            """
            CREATE TRIGGER IF NOT EXISTS trg_document_versions_prevent_delete
            BEFORE DELETE ON document_versions
            BEGIN
                SELECT RAISE(ABORT, 'Document versions are immutable');
            END
            """
        )
