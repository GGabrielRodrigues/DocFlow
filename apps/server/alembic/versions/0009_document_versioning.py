"""Add immutable document versions and institution AI consent.

Revision ID: 0009_document_versioning
Revises: 0008_transcription_job_payload
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_document_versioning"
down_revision: str | Sequence[str] | None = "0008_transcription_job_payload"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "institutions",
        sa.Column(
            "ai_processing_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.create_table(
        "documents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("author_id", sa.String(length=36), nullable=False),
        sa.Column("template_version_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("current_version_number", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'IN_VALIDATION', 'APPROVED', 'RETURNED')",
            name="ck_documents_status",
        ),
        sa.CheckConstraint(
            "current_version_number > 0",
            name="ck_documents_current_version_positive",
        ),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["template_version_id"], ["template_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_documents_institution_id", "documents", ["institution_id"])
    op.create_index("ix_documents_author_id", "documents", ["author_id"])
    op.create_index("ix_documents_template_version_id", "documents", ["template_version_id"])
    op.create_table(
        "document_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("editor_id", sa.String(length=36), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("sections", sa.JSON(), nullable=False),
        sa.Column("extracted_fields", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("change_type", sa.String(length=30), nullable=False),
        sa.Column("change_note", sa.Text(), nullable=True),
        sa.Column("restored_from_version_number", sa.Integer(), nullable=True),
        sa.Column("llm_provider", sa.String(length=50), nullable=True),
        sa.Column("llm_model", sa.String(length=100), nullable=True),
        sa.Column("llm_input_tokens", sa.Integer(), nullable=True),
        sa.Column("llm_output_tokens", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "version_number > 0",
            name="ck_document_versions_number_positive",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'IN_VALIDATION', 'APPROVED', 'RETURNED')",
            name="ck_document_versions_status",
        ),
        sa.CheckConstraint(
            "change_type IN ('CREATED', 'EDITED', 'SECTION_REGENERATED', 'RESTORED')",
            name="ck_document_versions_change_type",
        ),
        sa.CheckConstraint(
            "(llm_input_tokens IS NULL OR llm_input_tokens >= 0) AND "
            "(llm_output_tokens IS NULL OR llm_output_tokens >= 0)",
            name="ck_document_versions_llm_tokens_nonnegative",
        ),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["editor_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_id",
            "version_number",
            name="uq_document_versions_document_number",
        ),
    )
    op.create_index(
        "ix_document_versions_institution_id",
        "document_versions",
        ["institution_id"],
    )
    op.create_index("ix_document_versions_document_id", "document_versions", ["document_id"])
    op.create_index("ix_document_versions_editor_id", "document_versions", ["editor_id"])

    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute("SELECT docflow_enable_tenant_rls('documents')")
        op.execute("SELECT docflow_enable_tenant_rls('document_versions')")
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_document_version_modification()
            RETURNS TRIGGER
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'Document versions are immutable';
            END;
            $$;
            """
        )
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"""
                CREATE TRIGGER trg_document_versions_prevent_{operation.lower()}
                BEFORE {operation} ON document_versions
                FOR EACH ROW
                EXECUTE FUNCTION prevent_document_version_modification();
                """
            )
    elif dialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER trg_document_versions_prevent_update
            BEFORE UPDATE ON document_versions
            BEGIN
                SELECT RAISE(ABORT, 'Document versions are immutable');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_document_versions_prevent_delete
            BEFORE DELETE ON document_versions
            BEGIN
                SELECT RAISE(ABORT, 'Document versions are immutable');
            END
            """
        )


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_document_versions_prevent_delete ON document_versions")
        op.execute("DROP TRIGGER IF EXISTS trg_document_versions_prevent_update ON document_versions")
        op.execute("DROP FUNCTION IF EXISTS prevent_document_version_modification()")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_document_versions_prevent_delete")
        op.execute("DROP TRIGGER IF EXISTS trg_document_versions_prevent_update")

    op.drop_index("ix_document_versions_editor_id", table_name="document_versions")
    op.drop_index("ix_document_versions_document_id", table_name="document_versions")
    op.drop_index("ix_document_versions_institution_id", table_name="document_versions")
    op.drop_table("document_versions")
    op.drop_index("ix_documents_template_version_id", table_name="documents")
    op.drop_index("ix_documents_author_id", table_name="documents")
    op.drop_index("ix_documents_institution_id", table_name="documents")
    op.drop_table("documents")
    op.drop_column("institutions", "ai_processing_enabled")
