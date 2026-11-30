"""Add transcript editing, speakers, segments, and edit history.

Revision ID: 0005_transcript_editing
Revises: 0004_jobs
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_transcript_editing"
down_revision: str | Sequence[str] | None = "0004_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "transcripts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("media_id", sa.String(length=36), nullable=False),
        sa.Column("language", sa.String(length=20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["media_id"], ["media.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_transcripts_institution_id", "transcripts", ["institution_id"])
    op.create_index("ix_transcripts_media_id", "transcripts", ["media_id"])

    op.create_table(
        "speakers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("transcript_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("merged_into_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["transcript_id"], ["transcripts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["merged_into_id"], ["speakers.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_speakers_institution_id", "speakers", ["institution_id"])
    op.create_index("ix_speakers_transcript_id", "speakers", ["transcript_id"])

    op.create_table(
        "transcript_segments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("transcript_id", sa.String(length=36), nullable=False),
        sa.Column("speaker_id", sa.String(length=36), nullable=True),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(length=10000), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.CheckConstraint("start_ms >= 0", name="ck_transcript_segments_start_nonnegative"),
        sa.CheckConstraint("end_ms > start_ms", name="ck_transcript_segments_end_after_start"),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_transcript_segments_confidence_range",
        ),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["transcript_id"], ["transcripts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["speaker_id"], ["speakers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_transcript_segments_institution_id", "transcript_segments", ["institution_id"]
    )
    op.create_index(
        "ix_transcript_segments_transcript_id", "transcript_segments", ["transcript_id"]
    )
    op.create_index("ix_transcript_segments_speaker_id", "transcript_segments", ["speaker_id"])

    op.create_table(
        "transcript_edits",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("transcript_id", sa.String(length=36), nullable=False),
        sa.Column("editor_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["transcript_id"], ["transcripts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["editor_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "transcript_id",
            "version",
            name="uq_transcript_edits_transcript_version",
        ),
    )
    op.create_index("ix_transcript_edits_institution_id", "transcript_edits", ["institution_id"])
    op.create_index("ix_transcript_edits_transcript_id", "transcript_edits", ["transcript_id"])
    op.create_index("ix_transcript_edits_editor_id", "transcript_edits", ["editor_id"])

    if op.get_bind().dialect.name == "postgresql":
        for table in ("transcripts", "speakers", "transcript_segments", "transcript_edits"):
            op.execute(f"SELECT docflow_enable_tenant_rls('{table}')")
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_transcript_edit_modification()
            RETURNS TRIGGER
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'Transcript edit history is append-only';
            END;
            $$;
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_transcript_edits_prevent_update
            BEFORE UPDATE ON transcript_edits
            FOR EACH ROW
            EXECUTE FUNCTION prevent_transcript_edit_modification();
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_transcript_edits_prevent_delete
            BEFORE DELETE ON transcript_edits
            FOR EACH ROW
            EXECUTE FUNCTION prevent_transcript_edit_modification();
            """
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_transcript_edits_prevent_delete ON transcript_edits")
        op.execute("DROP TRIGGER IF EXISTS trg_transcript_edits_prevent_update ON transcript_edits")
        op.execute("DROP FUNCTION IF EXISTS prevent_transcript_edit_modification()")
    op.drop_index("ix_transcript_edits_editor_id", table_name="transcript_edits")
    op.drop_index("ix_transcript_edits_transcript_id", table_name="transcript_edits")
    op.drop_index("ix_transcript_edits_institution_id", table_name="transcript_edits")
    op.drop_table("transcript_edits")
    op.drop_index("ix_transcript_segments_speaker_id", table_name="transcript_segments")
    op.drop_index("ix_transcript_segments_transcript_id", table_name="transcript_segments")
    op.drop_index("ix_transcript_segments_institution_id", table_name="transcript_segments")
    op.drop_table("transcript_segments")
    op.drop_index("ix_speakers_transcript_id", table_name="speakers")
    op.drop_index("ix_speakers_institution_id", table_name="speakers")
    op.drop_table("speakers")
    op.drop_index("ix_transcripts_media_id", table_name="transcripts")
    op.drop_index("ix_transcripts_institution_id", table_name="transcripts")
    op.drop_table("transcripts")
