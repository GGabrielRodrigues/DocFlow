"""Usage records and per-institution quotas (BE-20).

Cria ``usage_records`` (lançamentos de consumo), ``quota_alerts`` (avisos já enviados)
e as colunas de cota em ``institutions`` (NULL = padrão das configurações). As mídias já
gravadas entram como lançamentos de armazenamento, para o saldo começar correto.

Revision ID: 0016_usage_quotas
Revises: 0013_media_size_bigint
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0016_usage_quotas"
down_revision: str | Sequence[str] | None = "0013_media_size_bigint"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Mídias cujo arquivo não chegou a ser gravado no storage.
_NOT_STORED_STATUSES = ("UPLOADING", "CANCELED")


def upgrade() -> None:
    with op.batch_alter_table("institutions") as batch:
        batch.add_column(sa.Column("quota_transcription_minutes", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("quota_llm_tokens", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("quota_storage_bytes", sa.BigInteger(), nullable=True))

    usage_records = op.create_table(
        "usage_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("metric", sa.String(length=30), nullable=False),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "institution_id", "idempotency_key", name="uq_usage_records_institution_key"
        ),
    )
    op.create_index("ix_usage_records_institution_id", "usage_records", ["institution_id"])
    op.create_index(
        "ix_usage_records_institution_metric_created",
        "usage_records",
        ["institution_id", "metric", "created_at"],
    )

    op.create_table(
        "quota_alerts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("metric", sa.String(length=30), nullable=False),
        sa.Column("period", sa.String(length=7), nullable=False),
        sa.Column("threshold", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "institution_id",
            "metric",
            "period",
            "threshold",
            name="uq_quota_alerts_once_per_period",
        ),
    )
    op.create_index("ix_quota_alerts_institution_id", "quota_alerts", ["institution_id"])

    media = sa.table(
        "media",
        sa.column("id", sa.String()),
        sa.column("institution_id", sa.String()),
        sa.column("size_bytes", sa.BigInteger()),
        sa.column("status", sa.String()),
    )
    rows = op.get_bind().execute(
        sa.select(media.c.id, media.c.institution_id, media.c.size_bytes).where(
            media.c.status.not_in(_NOT_STORED_STATUSES)
        )
    )
    now = datetime.now(UTC)
    backfill = [
        {
            "id": str(uuid4()),
            "institution_id": institution_id,
            "metric": "STORAGE_BYTES",
            "quantity": int(size_bytes),
            "source_type": "media",
            "source_id": media_id,
            "idempotency_key": f"media:{media_id}:stored",
            "created_at": now,
        }
        for media_id, institution_id, size_bytes in rows
    ]
    if backfill:
        op.bulk_insert(usage_records, backfill)


def downgrade() -> None:
    op.drop_index("ix_quota_alerts_institution_id", table_name="quota_alerts")
    op.drop_table("quota_alerts")
    op.drop_index("ix_usage_records_institution_metric_created", table_name="usage_records")
    op.drop_index("ix_usage_records_institution_id", table_name="usage_records")
    op.drop_table("usage_records")
    with op.batch_alter_table("institutions") as batch:
        batch.drop_column("quota_storage_bytes")
        batch.drop_column("quota_llm_tokens")
        batch.drop_column("quota_transcription_minutes")
