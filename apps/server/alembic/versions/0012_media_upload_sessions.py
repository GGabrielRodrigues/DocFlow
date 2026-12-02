"""Persist multipart media upload sessions.

Revision ID: 0012_media_upload_sessions
Revises: 0011_meeting_minutes_extraction_fields
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_media_upload_sessions"
down_revision: str | Sequence[str] | None = "0011_meeting_minutes_extraction_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media_upload_sessions",
        sa.Column("media_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("author_id", sa.String(length=36), nullable=True),
        sa.Column("storage_bucket", sa.String(length=63), nullable=False),
        sa.Column("storage_key", sa.String(length=1024), nullable=False),
        sa.Column("multipart_upload_id", sa.String(length=255), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("declared_duration_seconds", sa.Integer(), nullable=False),
        sa.Column("total_parts", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("media_id"),
    )
    op.create_index(
        "ix_media_upload_sessions_institution_id",
        "media_upload_sessions",
        ["institution_id"],
    )
    op.create_index(
        "ix_media_upload_sessions_expires_at",
        "media_upload_sessions",
        ["expires_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_media_upload_sessions_expires_at", table_name="media_upload_sessions")
    op.drop_index("ix_media_upload_sessions_institution_id", table_name="media_upload_sessions")
    op.drop_table("media_upload_sessions")
