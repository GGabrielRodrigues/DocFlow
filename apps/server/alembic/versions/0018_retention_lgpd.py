"""Retenção configurável e direitos do titular (BE-21, RF-30, RF-31, RN-14).

- ``institutions.retention_days``: prazo de retenção de mídias e transcrições (padrão 90 dias).
- ``users.anonymized_at``: marca o usuário anonimizado a pedido do titular (RF-31).
- PostgreSQL: o histórico de edições de transcrição continua append-only, mas a exclusão passa
  a ser permitida quando a transação habilita ``app.lgpd_purge`` (rotina de retenção). Sem isso,
  a exclusão em cascata de uma transcrição editada falharia no trigger.

Revision ID: 0018_retention_lgpd
Revises: 0014_media_compression (arquivo 0017_media_compression.py)
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_retention_lgpd"
down_revision: str | Sequence[str] | None = "0014_media_compression"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_PURGE_AWARE_TRIGGER_FUNCTION = """
CREATE OR REPLACE FUNCTION prevent_transcript_edit_modification()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE'
        AND coalesce(current_setting('app.lgpd_purge', true), '') = 'on' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'Transcript edit history is append-only';
END;
$$;
"""

_ORIGINAL_TRIGGER_FUNCTION = """
CREATE OR REPLACE FUNCTION prevent_transcript_edit_modification()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'Transcript edit history is append-only';
END;
$$;
"""


def upgrade() -> None:
    with op.batch_alter_table("institutions") as batch:
        batch.add_column(
            sa.Column(
                "retention_days",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("90"),
            )
        )
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("anonymized_at", sa.DateTime(timezone=True), nullable=True))

    if op.get_bind().dialect.name == "postgresql":
        op.execute(_PURGE_AWARE_TRIGGER_FUNCTION)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(_ORIGINAL_TRIGGER_FUNCTION)
    with op.batch_alter_table("users") as batch:
        batch.drop_column("anonymized_at")
    with op.batch_alter_table("institutions") as batch:
        batch.drop_column("retention_days")
