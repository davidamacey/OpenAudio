"""Add new ML model tables and columns for BEATs, AST, Emotion2Vec+, Silero VAD.

Revision ID: 004_new_ml_models
Revises: 003_users_auth
Create Date: 2025-02-01 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

# revision identifiers
revision = "004_new_ml_models"
down_revision = "003_users_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add model column to sound_events table
    op.add_column(
        "sound_events",
        sa.Column("model", sa.String(50), nullable=True, index=True),
    )
    # Backfill existing rows to "yamnet"
    op.execute("UPDATE sound_events SET model = 'yamnet' WHERE model IS NULL")

    # Create vad_segments table
    op.create_table(
        "vad_segments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("start_time", sa.Float(), nullable=False),
        sa.Column("end_time", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("is_speech", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("model", sa.String(50), nullable=True, server_default="silero_vad"),
        sa.Column("vad_metadata", JSONB, nullable=True),
        sa.Column(
            "file_id",
            UUID(as_uuid=True),
            sa.ForeignKey("audio_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_vad_segments_file_id", "vad_segments", ["file_id"])
    op.create_index("ix_vad_segments_start_time", "vad_segments", ["start_time"])
    op.create_index("ix_vad_segments_end_time", "vad_segments", ["end_time"])

    # Create emotion_segments table
    op.create_table(
        "emotion_segments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("start_time", sa.Float(), nullable=False),
        sa.Column("end_time", sa.Float(), nullable=False),
        sa.Column("emotion", sa.String(50), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("scores", JSONB, nullable=True),
        sa.Column("model", sa.String(50), nullable=True, server_default="emotion2vec_plus"),
        sa.Column("emotion_metadata", JSONB, nullable=True),
        sa.Column(
            "file_id",
            UUID(as_uuid=True),
            sa.ForeignKey("audio_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "speaker_segment_id",
            UUID(as_uuid=True),
            sa.ForeignKey("speaker_segments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_emotion_segments_file_id", "emotion_segments", ["file_id"])
    op.create_index("ix_emotion_segments_start_time", "emotion_segments", ["start_time"])
    op.create_index("ix_emotion_segments_end_time", "emotion_segments", ["end_time"])
    op.create_index("ix_emotion_segments_emotion", "emotion_segments", ["emotion"])
    op.create_index(
        "ix_emotion_segments_speaker_segment_id", "emotion_segments", ["speaker_segment_id"]
    )


def downgrade() -> None:
    op.drop_table("emotion_segments")
    op.drop_table("vad_segments")
    op.drop_column("sound_events", "model")
