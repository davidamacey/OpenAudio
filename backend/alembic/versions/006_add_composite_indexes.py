"""add composite indexes for query performance

Revision ID: 006_composite_indexes
Revises: 005_file_hash
Create Date: 2026-02-14

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = "006_composite_indexes"
down_revision = "005_file_hash"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_task_file_type_status", "tasks", ["file_id", "task_type", "status"])
    op.create_index("ix_sound_event_file_model", "sound_events", ["file_id", "model"])
    op.create_index("ix_speaker_segment_file_start", "speaker_segments", ["file_id", "start_time"])
    op.create_index("ix_vad_segment_file_speech", "vad_segments", ["file_id", "is_speech"])
    op.create_index("ix_emotion_segment_file_start", "emotion_segments", ["file_id", "start_time"])


def downgrade() -> None:
    op.drop_index("ix_emotion_segment_file_start", table_name="emotion_segments")
    op.drop_index("ix_vad_segment_file_speech", table_name="vad_segments")
    op.drop_index("ix_speaker_segment_file_start", table_name="speaker_segments")
    op.drop_index("ix_sound_event_file_model", table_name="sound_events")
    op.drop_index("ix_task_file_type_status", table_name="tasks")
