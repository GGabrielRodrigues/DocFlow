"""Persist media metadata and validation errors.

Revision ID: 0007_media_metadata
Revises: 0006_document_templates
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_media_metadata"
down_revision: str | Sequence[str] | None = "0006_document_templates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("media", sa.Column("duration_seconds", sa.Float(), nullable=True))
    op.add_column("media", sa.Column("audio_codec", sa.String(length=100), nullable=True))
    op.add_column("media", sa.Column("video_codec", sa.String(length=100), nullable=True))
    op.add_column("media", sa.Column("width", sa.Integer(), nullable=True))
    op.add_column("media", sa.Column("height", sa.Integer(), nullable=True))
    op.add_column("media", sa.Column("has_audio", sa.Boolean(), nullable=True))
    op.add_column("media", sa.Column("validation_error", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("media", "validation_error")
    op.drop_column("media", "has_audio")
    op.drop_column("media", "height")
    op.drop_column("media", "width")
    op.drop_column("media", "video_codec")
    op.drop_column("media", "audio_codec")
    op.drop_column("media", "duration_seconds")
