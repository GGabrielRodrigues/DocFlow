"""Persist job parameters for transcription requests.

Revision ID: 0008_transcription_job_payload
Revises: 0007_media_metadata
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_transcription_job_payload"
down_revision: str | Sequence[str] | None = "0007_media_metadata"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column(
            "payload",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )


def downgrade() -> None:
    op.drop_column("jobs", "payload")
