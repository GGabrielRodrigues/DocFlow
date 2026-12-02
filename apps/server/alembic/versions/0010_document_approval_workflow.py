"""Add configurable document approval policy and status snapshots.

Revision ID: 0010_document_approval_workflow
Revises: 0009_document_versioning
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_document_approval_workflow"
down_revision: str | Sequence[str] | None = "0009_document_versioning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_CHANGE_TYPES = "'CREATED', 'EDITED', 'SECTION_REGENERATED', 'RESTORED', 'STATUS_CHANGED'"
_PREVIOUS_CHANGE_TYPES = "'CREATED', 'EDITED', 'SECTION_REGENERATED', 'RESTORED'"


def _drop_sqlite_version_triggers() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_document_versions_prevent_update")
    op.execute("DROP TRIGGER IF EXISTS trg_document_versions_prevent_delete")


def _create_sqlite_version_triggers() -> None:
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


def upgrade() -> None:
    op.add_column(
        "institutions",
        sa.Column(
            "allow_author_self_approval",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    is_sqlite = op.get_bind().dialect.name == "sqlite"
    if is_sqlite:
        _drop_sqlite_version_triggers()
    with op.batch_alter_table("document_versions") as batch_op:
        batch_op.drop_constraint("ck_document_versions_change_type", type_="check")
        batch_op.create_check_constraint(
            "ck_document_versions_change_type",
            f"change_type IN ({_CHANGE_TYPES})",
        )
    if is_sqlite:
        _create_sqlite_version_triggers()


def downgrade() -> None:
    is_sqlite = op.get_bind().dialect.name == "sqlite"
    if is_sqlite:
        _drop_sqlite_version_triggers()
    with op.batch_alter_table("document_versions") as batch_op:
        batch_op.drop_constraint("ck_document_versions_change_type", type_="check")
        batch_op.create_check_constraint(
            "ck_document_versions_change_type",
            f"change_type IN ({_PREVIOUS_CHANGE_TYPES})",
        )
    if is_sqlite:
        _create_sqlite_version_triggers()
    op.drop_column("institutions", "allow_author_self_approval")
