"""Add extraction fields to the default meeting-minutes template.

Revision ID: 0011_meeting_minutes_extraction_fields
Revises: 0010_document_approval_workflow
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0011_meeting_minutes_extraction_fields"
down_revision: str | Sequence[str] | None = "0010_document_approval_workflow"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FIELDS_SCHEMA = [
    {"key": "data_reuniao", "label": "Data da reunião", "type": "date", "required": True},
    {
        "key": "participantes",
        "label": "Participantes",
        "type": "list",
        "required": True,
        "validation": {"min_items": 1},
    },
    {"key": "pauta", "label": "Pauta", "type": "text", "required": True},
    {
        "key": "deliberacoes",
        "label": "Deliberações",
        "type": "list",
        "required": True,
        "validation": {"min_items": 1},
    },
    {"key": "responsaveis", "label": "Responsáveis", "type": "list", "required": False},
    {"key": "prazos", "label": "Prazos", "type": "list", "required": False},
    {
        "key": "encaminhamentos",
        "label": "Encaminhamentos",
        "type": "list",
        "required": False,
    },
]
_BODY_CONTENT = (
    "<h1>Ata de reunião</h1><p>Data: {{ data_reuniao }}</p>"
    "<h2>Participantes</h2><p>{{ participantes | join(', ') }}</p>"
    "<h2>Pauta</h2><p>{{ pauta }}</p><h2>Deliberações</h2>"
    "<ul>{% for item in deliberacoes %}<li>{{ item }}</li>{% endfor %}</ul>"
    "{% if responsaveis %}<h2>Responsáveis</h2><ul>"
    "{% for item in responsaveis %}<li>{{ item }}</li>{% endfor %}</ul>{% endif %}"
    "{% if prazos %}<h2>Prazos</h2><ul>"
    "{% for item in prazos %}<li>{{ item }}</li>{% endfor %}</ul>{% endif %}"
    "{% if encaminhamentos %}<h2>Encaminhamentos</h2><ul>"
    "{% for item in encaminhamentos %}<li>{{ item }}</li>{% endfor %}</ul>{% endif %}"
)


def upgrade() -> None:
    bind = op.get_bind()
    # O id desta revisão tem 38 caracteres e o Alembic cria `alembic_version.version_num`
    # como VARCHAR(32): no Postgres, gravar a versão falhava e derrubava o upgrade inteiro.
    # Amplia a coluna antes (no SQLite o tamanho não é imposto). O id não foi encurtado
    # porque bancos SQLite locais já podem estar marcados com ele.
    if bind.dialect.name == "postgresql":
        op.alter_column(
            "alembic_version",
            "version_num",
            existing_type=sa.String(32),
            type_=sa.String(64),
            existing_nullable=False,
        )
    template_id = bind.execute(
        sa.text("SELECT id FROM templates WHERE system_key = :system_key"),
        {"system_key": "ATA"},
    ).scalar_one()
    op.bulk_insert(
        sa.table(
            "template_versions",
            sa.column("id", sa.String(length=36)),
            sa.column("template_id", sa.String(length=36)),
            sa.column("institution_id", sa.String(length=36)),
            sa.column("published_by_id", sa.String(length=36)),
            sa.column("version_number", sa.Integer()),
            sa.column("fields_schema", sa.JSON()),
            sa.column("body_format", sa.String(length=20)),
            sa.column("body_content", sa.LargeBinary()),
            sa.column("created_at", sa.DateTime(timezone=True)),
        ),
        [
            {
                "id": str(uuid4()),
                "template_id": template_id,
                "institution_id": None,
                "published_by_id": None,
                "version_number": 2,
                "fields_schema": _FIELDS_SCHEMA,
                "body_format": "HTML",
                "body_content": _BODY_CONTENT.encode("utf-8"),
                "created_at": datetime.now(UTC),
            }
        ],
    )
    bind.execute(
        sa.text("UPDATE templates SET current_version_number = 2 WHERE system_key = :system_key"),
        {"system_key": "ATA"},
    )


def _drop_immutability_triggers() -> None:
    dialect = op.get_bind().dialect.name
    for operation in ("update", "delete"):
        op.execute(
            f"DROP TRIGGER IF EXISTS trg_template_versions_prevent_{operation}"
            + (" ON template_versions" if dialect == "postgresql" else "")
        )


def _create_immutability_triggers() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"""
                CREATE TRIGGER trg_template_versions_prevent_{operation.lower()}
                BEFORE {operation} ON template_versions
                FOR EACH ROW
                EXECUTE FUNCTION prevent_template_version_modification();
                """
            )
    elif dialect == "sqlite":
        for operation in ("update", "delete"):
            op.execute(
                f"""
                CREATE TRIGGER trg_template_versions_prevent_{operation}
                BEFORE {operation.upper()} ON template_versions
                BEGIN
                    SELECT RAISE(ABORT, 'Published template versions are immutable');
                END
                """
            )


def downgrade() -> None:
    bind = op.get_bind()
    template_id = bind.execute(
        sa.text("SELECT id FROM templates WHERE system_key = :system_key"),
        {"system_key": "ATA"},
    ).scalar_one()
    _drop_immutability_triggers()
    bind.execute(
        sa.text(
            "DELETE FROM template_versions WHERE template_id = :template_id AND version_number = 2"
        ),
        {"template_id": template_id},
    )
    bind.execute(
        sa.text("UPDATE templates SET current_version_number = 1 WHERE system_key = :system_key"),
        {"system_key": "ATA"},
    )
    _create_immutability_triggers()
