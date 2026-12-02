"""Widen media.size_bytes to BIGINT.

A coluna era INTEGER (até ~2,1 GB no Postgres), abaixo do limite de upload de 10 GB.

Revision ID: 0013_media_size_bigint
Revises: 0012_media_upload_sessions
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_media_size_bigint"
down_revision: str | Sequence[str] | None = "0012_media_upload_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("media") as batch:
        batch.alter_column(
            "size_bytes",
            existing_type=sa.Integer(),
            type_=sa.BigInteger(),
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("media") as batch:
        batch.alter_column(
            "size_bytes",
            existing_type=sa.BigInteger(),
            type_=sa.Integer(),
            existing_nullable=False,
        )
