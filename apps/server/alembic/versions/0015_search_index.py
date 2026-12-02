"""Índices de busca textual (BE-19).

Índices GIN com `tsvector` (configuração `portuguese`) para a busca global de documentos
(título e seções da versão) e trechos de transcrição. Só no PostgreSQL: no SQLite a busca
usa `LIKE` e não há índice equivalente.

As expressões precisam ser idênticas às de `docflow.application.search`
(`DOCUMENT_VERSION_TSVECTOR_SQL` e `TRANSCRIPT_SEGMENT_TSVECTOR_SQL`) para o planejador
usar o índice; ficam copiadas aqui porque a migração não deve depender do código vivo.

Revision ID: 0015_search_index
Revises: 0013_media_size_bigint
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015_search_index"
down_revision: str | Sequence[str] | None = "0013_media_size_bigint"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DOCUMENT_VERSION_TSVECTOR_SQL = (
    "(to_tsvector('portuguese'::regconfig, coalesce(document_versions.title, '')) || "
    "jsonb_to_tsvector('portuguese'::regconfig, document_versions.sections::jsonb, "
    "'[\"string\"]'))"
)
TRANSCRIPT_SEGMENT_TSVECTOR_SQL = "to_tsvector('portuguese'::regconfig, transcript_segments.text)"


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(
        "CREATE INDEX ix_document_versions_search ON document_versions "
        f"USING gin ({DOCUMENT_VERSION_TSVECTOR_SQL})"
    )
    op.execute(
        "CREATE INDEX ix_transcript_segments_search ON transcript_segments "
        f"USING gin ({TRANSCRIPT_SEGMENT_TSVECTOR_SQL})"
    )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP INDEX IF EXISTS ix_transcript_segments_search")
    op.execute("DROP INDEX IF EXISTS ix_document_versions_search")
