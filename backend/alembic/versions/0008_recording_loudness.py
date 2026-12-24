"""How loud a recording is, as the audio engine measures it: one row for each recording that has it, for
playing and exporting at an even level. Of the recordings there are, each gets its row with its next analysis.

A table and not columns of `recordings`: the peaks are a byte for every second, and every page of the library
reads `recordings`.

Downgrade: the table goes. The older application does not know it, and an analysis measures again.

Revision ID: 0008_recording_loudness
Revises: 0007_engine_speech
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_recording_loudness"
down_revision = "0007_engine_speech"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recording_loudness",
        sa.Column("recording_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("integrated_lufs", sa.Double(), nullable=True),
        sa.Column("true_peak_dbtp", sa.Double(), nullable=True),
        sa.Column("peaks_dbtp", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_recording_loudness_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("recording_id", name=op.f("pk_recording_loudness")),
    )


def downgrade() -> None:
    op.drop_table("recording_loudness")
