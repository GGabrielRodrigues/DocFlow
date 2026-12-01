"""Add document templates, immutable versions, and system defaults.

Revision ID: 0006_document_templates
Revises: 0005_transcript_editing
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0006_document_templates"
down_revision: str | Sequence[str] | None = "0005_transcript_editing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


INITIAL_SYSTEM_TEMPLATES: tuple[dict[str, object], ...] = (
    {
        "system_key": "ATA",
        "name": "Ata de reunião",
        "category": "ATA",
        "description": "Modelo padrão para registro de reuniões e deliberações.",
        "fields_schema": [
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
        ],
        "body_format": "HTML",
        "body_content": (
            "<h1>Ata de reunião</h1><p>Data: {{ data_reuniao }}</p>"
            "<h2>Participantes</h2><p>{{ participantes | join(', ') }}</p>"
            "<h2>Pauta</h2><p>{{ pauta }}</p><h2>Deliberações</h2>"
            "<ul>{% for item in deliberacoes %}<li>{{ item }}</li>{% endfor %}</ul>"
        ),
    },
    {
        "system_key": "OFICIO",
        "name": "Ofício",
        "category": "OFICIO",
        "description": "Modelo padrão de comunicação oficial.",
        "fields_schema": [
            {"key": "numero", "label": "Número", "type": "text", "required": True},
            {"key": "data", "label": "Data", "type": "date", "required": True},
            {"key": "destinatario", "label": "Destinatário", "type": "text", "required": True},
            {"key": "assunto", "label": "Assunto", "type": "text", "required": True},
            {"key": "corpo", "label": "Corpo", "type": "text", "required": True},
        ],
        "body_format": "HTML",
        "body_content": (
            "<p>Ofício nº {{ numero }}</p><p>{{ data }}</p>"
            "<p>À(ao) {{ destinatario }}</p><p>Assunto: {{ assunto }}</p><p>{{ corpo }}</p>"
        ),
    },
    {
        "system_key": "MEMORANDO",
        "name": "Memorando",
        "category": "MEMORANDO",
        "description": "Modelo padrão de comunicação administrativa interna.",
        "fields_schema": [
            {"key": "numero", "label": "Número", "type": "text", "required": True},
            {"key": "data", "label": "Data", "type": "date", "required": True},
            {"key": "destinatario", "label": "Destinatário", "type": "text", "required": True},
            {"key": "remetente", "label": "Remetente", "type": "text", "required": True},
            {"key": "assunto", "label": "Assunto", "type": "text", "required": True},
            {"key": "corpo", "label": "Corpo", "type": "text", "required": True},
        ],
        "body_format": "HTML",
        "body_content": (
            "<h1>Memorando nº {{ numero }}</h1><p>Data: {{ data }}</p>"
            "<p>Para: {{ destinatario }}</p><p>De: {{ remetente }}</p>"
            "<p>Assunto: {{ assunto }}</p><p>{{ corpo }}</p>"
        ),
    },
    {
        "system_key": "PRESTACAO_CONTAS",
        "name": "Prestação de contas",
        "category": "PRESTACAO_CONTAS",
        "description": "Modelo padrão para relatório de prestação de contas.",
        "fields_schema": [
            {
                "key": "periodo_inicio",
                "label": "Início do período",
                "type": "date",
                "required": True,
            },
            {
                "key": "periodo_fim",
                "label": "Fim do período",
                "type": "date",
                "required": True,
            },
            {"key": "responsavel", "label": "Responsável", "type": "text", "required": True},
            {
                "key": "despesas",
                "label": "Despesas",
                "type": "list",
                "required": True,
                "validation": {"min_items": 1},
            },
            {
                "key": "observacoes",
                "label": "Observações",
                "type": "text",
                "required": False,
            },
        ],
        "body_format": "HTML",
        "body_content": (
            "<h1>Prestação de contas</h1>"
            "<p>Período: {{ periodo_inicio }} a {{ periodo_fim }}</p>"
            "<p>Responsável: {{ responsavel }}</p><h2>Despesas</h2>"
            "<ul>{% for item in despesas %}<li>{{ item }}</li>{% endfor %}</ul>"
            "<p>{{ observacoes }}</p>"
        ),
    },
)


def upgrade() -> None:
    op.create_table(
        "templates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=True),
        sa.Column("system_key", sa.String(length=50), nullable=True),
        sa.Column("created_by_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_system_default", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("current_version_number", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "current_version_number > 0",
            name="ck_templates_current_version_positive",
        ),
        sa.CheckConstraint(
            "(is_system_default = TRUE AND institution_id IS NULL AND system_key IS NOT NULL) "
            "OR (is_system_default = FALSE AND institution_id IS NOT NULL AND system_key IS NULL)",
            name="ck_templates_system_scope",
        ),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "name", name="uq_templates_institution_name"),
        sa.UniqueConstraint("system_key", name="uq_templates_system_key"),
    )
    op.create_index("ix_templates_institution_id", "templates", ["institution_id"])
    op.create_index("ix_templates_created_by_id", "templates", ["created_by_id"])
    op.create_index("ix_templates_category", "templates", ["category"])
    op.create_index("ix_templates_is_active", "templates", ["is_active"])

    op.create_table(
        "template_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("template_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=True),
        sa.Column("published_by_id", sa.String(length=36), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("fields_schema", sa.JSON(), nullable=False),
        sa.Column("body_format", sa.String(length=20), nullable=False),
        sa.Column("body_content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "version_number > 0",
            name="ck_template_versions_number_positive",
        ),
        sa.CheckConstraint(
            "body_format IN ('HTML', 'DOCX')",
            name="ck_template_versions_body_format",
        ),
        sa.ForeignKeyConstraint(["template_id"], ["templates.id"]),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["published_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "template_id",
            "version_number",
            name="uq_template_versions_template_number",
        ),
    )
    op.create_index("ix_template_versions_template_id", "template_versions", ["template_id"])
    op.create_index(
        "ix_template_versions_institution_id",
        "template_versions",
        ["institution_id"],
    )
    op.create_index(
        "ix_template_versions_published_by_id",
        "template_versions",
        ["published_by_id"],
    )

    now = datetime.now(UTC)
    template_rows = []
    version_rows = []
    for definition in INITIAL_SYSTEM_TEMPLATES:
        template_id = str(uuid4())
        template_rows.append(
            {
                "id": template_id,
                "institution_id": None,
                "system_key": definition["system_key"],
                "created_by_id": None,
                "name": definition["name"],
                "category": definition["category"],
                "description": definition["description"],
                "is_system_default": True,
                "is_active": True,
                "current_version_number": 1,
                "created_at": now,
                "updated_at": now,
            }
        )
        version_rows.append(
            {
                "id": str(uuid4()),
                "template_id": template_id,
                "institution_id": None,
                "published_by_id": None,
                "version_number": 1,
                "fields_schema": definition["fields_schema"],
                "body_format": definition["body_format"],
                "body_content": str(definition["body_content"]).encode("utf-8"),
                "created_at": now,
            }
        )
    op.bulk_insert(
        sa.table("templates", *[sa.column(column) for column in template_rows[0]]), template_rows
    )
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
        version_rows,
    )

    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        for table in ("templates", "template_versions"):
            op.execute(f"SELECT docflow_enable_tenant_rls('{table}')")
            op.execute(f"DROP POLICY tenant_isolation_policy ON {table}")
            op.execute(
                f"""
                CREATE POLICY {table}_read_policy ON {table}
                FOR SELECT
                USING (
                    institution_id IS NULL
                    OR institution_id::text =
                        current_setting('app.current_institution_id', true)
                )
                """
            )
            op.execute(
                f"""
                CREATE POLICY {table}_insert_policy ON {table}
                FOR INSERT
                WITH CHECK (
                    institution_id::text =
                        current_setting('app.current_institution_id', true)
                )
                """
            )
            op.execute(
                f"""
                CREATE POLICY {table}_update_policy ON {table}
                FOR UPDATE
                USING (
                    institution_id::text =
                        current_setting('app.current_institution_id', true)
                )
                WITH CHECK (
                    institution_id::text =
                        current_setting('app.current_institution_id', true)
                )
                """
            )
            op.execute(
                f"""
                CREATE POLICY {table}_delete_policy ON {table}
                FOR DELETE
                USING (
                    institution_id::text =
                        current_setting('app.current_institution_id', true)
                )
                """
            )
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_template_version_modification()
            RETURNS TRIGGER
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'Published template versions are immutable';
            END;
            $$;
            """
        )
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
        op.execute(
            """
            CREATE TRIGGER trg_template_versions_prevent_update
            BEFORE UPDATE ON template_versions
            BEGIN
                SELECT RAISE(ABORT, 'Published template versions are immutable');
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_template_versions_prevent_delete
            BEFORE DELETE ON template_versions
            BEGIN
                SELECT RAISE(ABORT, 'Published template versions are immutable');
            END
            """
        )


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_template_versions_prevent_delete ON template_versions"
        )
        op.execute(
            "DROP TRIGGER IF EXISTS trg_template_versions_prevent_update ON template_versions"
        )
        op.execute("DROP FUNCTION IF EXISTS prevent_template_version_modification()")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_template_versions_prevent_delete")
        op.execute("DROP TRIGGER IF EXISTS trg_template_versions_prevent_update")

    op.drop_index("ix_template_versions_published_by_id", table_name="template_versions")
    op.drop_index("ix_template_versions_institution_id", table_name="template_versions")
    op.drop_index("ix_template_versions_template_id", table_name="template_versions")
    op.drop_table("template_versions")
    op.drop_index("ix_templates_is_active", table_name="templates")
    op.drop_index("ix_templates_category", table_name="templates")
    op.drop_index("ix_templates_created_by_id", table_name="templates")
    op.drop_index("ix_templates_institution_id", table_name="templates")
    op.drop_table("templates")
