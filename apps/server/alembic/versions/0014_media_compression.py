"""Compressão de vídeo (WK-09/BE-27): resultado do job e origem da mídia derivada.

- `jobs.result`: saída do job ao concluir (na compressão, a nova mídia e os tamanhos).
- `media.source_media_id`: mídia de origem de uma mídia gerada por compressão (RN-18).

Revision ID: 0014_media_compression
Revises: 0016_usage_quotas

O número 0014 é anterior à 0016, mas esta revisão vem depois dela: o id já está gravado em
`alembic_version` de produção e não pode mudar (uma troca para 0017 derrubou o deploy).

Encadeada depois de `0016_usage_quotas` (BE-20) e `0015_search_index` (BE-19), que
entraram na main antes desta migração.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_media_compression"
down_revision: str | Sequence[str] | None = "0016_usage_quotas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("jobs") as batch:
        batch.add_column(sa.Column("result", sa.JSON(), nullable=True))
    with op.batch_alter_table("media") as batch:
        batch.add_column(sa.Column("source_media_id", sa.String(length=36), nullable=True))
        batch.create_foreign_key(
            "fk_media_source_media_id_media",
            "media",
            ["source_media_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_media_source_media_id", ["source_media_id"])


def downgrade() -> None:
    with op.batch_alter_table("media") as batch:
        batch.drop_index("ix_media_source_media_id")
        batch.drop_constraint("fk_media_source_media_id_media", type_="foreignkey")
        batch.drop_column("source_media_id")
    with op.batch_alter_table("jobs") as batch:
        batch.drop_column("result")
