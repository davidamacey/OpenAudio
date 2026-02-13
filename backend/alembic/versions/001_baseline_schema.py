"""baseline schema

Revision ID: 001_baseline
Revises:
Create Date: 2025-02-06

Complete database schema generated from ORM models.
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    """Create all tables."""
    # Enable required extensions
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
    op.execute('CREATE EXTENSION IF NOT EXISTS "vector"')

    # ========================================
    # COLLECTIONS TABLE
    # ========================================
    op.create_table(
        "collections",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("collection_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_collections_name"), "collections", ["name"])

    # ========================================
    # AUDIO FILES TABLE
    # ========================================
    op.create_table(
        "audio_files",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_path", sa.String(512), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("file_format", sa.String(20), nullable=False),
        sa.Column("duration", sa.Float(), nullable=True),
        sa.Column("sample_rate", sa.Integer(), nullable=True),
        sa.Column("channels", sa.Integer(), nullable=True),
        sa.Column("bit_depth", sa.Integer(), nullable=True),
        sa.Column("file_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "collection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("collections.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audio_files_name"), "audio_files", ["name"])
    op.create_index(op.f("ix_audio_files_collection_id"), "audio_files", ["collection_id"])

    # ========================================
    # TASKS TABLE
    # ========================================
    op.create_table(
        "tasks",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("task_type", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("progress", sa.Float(), nullable=True),
        sa.Column("celery_task_id", sa.String(255), nullable=True),
        sa.Column("parameters", postgresql.JSONB(), nullable=True),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("audio_files.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('pending', 'queued', 'processing', 'completed', 'failed', 'cancelled')",
            name="tasks_status_check",
        ),
    )
    op.create_index(op.f("ix_tasks_task_type"), "tasks", ["task_type"])
    op.create_index(op.f("ix_tasks_status"), "tasks", ["status"])
    op.create_index(op.f("ix_tasks_celery_task_id"), "tasks", ["celery_task_id"])
    op.create_index(op.f("ix_tasks_file_id"), "tasks", ["file_id"])

    # ========================================
    # SPEAKERS TABLE
    # ========================================
    op.create_table(
        "speakers",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("embedding", Vector(256), nullable=True),
        sa.Column("embedding_model", sa.String(100), nullable=True),
        sa.Column("total_speaking_time", sa.Float(), nullable=True),
        sa.Column("segment_count", sa.Integer(), nullable=True),
        sa.Column("speaker_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("audio_files.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "collection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("collections.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_speakers_name"), "speakers", ["name"])
    op.create_index(op.f("ix_speakers_file_id"), "speakers", ["file_id"])
    op.create_index(op.f("ix_speakers_collection_id"), "speakers", ["collection_id"])

    # HNSW index for cosine similarity search on speaker embeddings
    op.execute(
        """
        CREATE INDEX ix_speakers_embedding_cosine ON speakers
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 24, ef_construction = 128)
        """
    )

    # ========================================
    # SPEAKER SEGMENTS TABLE
    # ========================================
    op.create_table(
        "speaker_segments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("start_time", sa.Float(), nullable=False),
        sa.Column("end_time", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("is_overlap", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("segment_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("audio_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "speaker_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("speakers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_speaker_segments_start_time"), "speaker_segments", ["start_time"])
    op.create_index(op.f("ix_speaker_segments_end_time"), "speaker_segments", ["end_time"])
    op.create_index(op.f("ix_speaker_segments_file_id"), "speaker_segments", ["file_id"])
    op.create_index(op.f("ix_speaker_segments_speaker_id"), "speaker_segments", ["speaker_id"])

    # ========================================
    # OVERLAP REGIONS TABLE
    # ========================================
    op.create_table(
        "overlap_regions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("audio_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("start_time", sa.Float(), nullable=False),
        sa.Column("end_time", sa.Float(), nullable=False),
        sa.Column("speaker_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_overlap_regions_file_id"), "overlap_regions", ["file_id"])

    # ========================================
    # AUDIO METRICS TABLE
    # ========================================
    op.create_table(
        "audio_metrics",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("rms", sa.Float(), nullable=True),
        sa.Column("peak", sa.Float(), nullable=True),
        sa.Column("lufs", sa.Float(), nullable=True),
        sa.Column("dynamic_range", sa.Float(), nullable=True),
        sa.Column("spectral_centroid", sa.Float(), nullable=True),
        sa.Column("spectral_bandwidth", sa.Float(), nullable=True),
        sa.Column("spectral_rolloff", sa.Float(), nullable=True),
        sa.Column("zero_crossing_rate", sa.Float(), nullable=True),
        sa.Column("tempo", sa.Float(), nullable=True),
        sa.Column("beat_count", sa.Integer(), nullable=True),
        sa.Column("key", postgresql.JSONB(), nullable=True),
        sa.Column("mfcc_mean", postgresql.ARRAY(sa.Float()), nullable=True),
        sa.Column("chroma_mean", postgresql.ARRAY(sa.Float()), nullable=True),
        sa.Column("features", postgresql.JSONB(), nullable=True),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("audio_files.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audio_metrics_file_id"), "audio_metrics", ["file_id"])

    # ========================================
    # SOUND EVENTS TABLE
    # ========================================
    op.create_table(
        "sound_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("label", sa.String(255), nullable=False),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column("start_time", sa.Float(), nullable=False),
        sa.Column("end_time", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("event_metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("audio_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_sound_events_label"), "sound_events", ["label"])
    op.create_index(op.f("ix_sound_events_category"), "sound_events", ["category"])
    op.create_index(op.f("ix_sound_events_start_time"), "sound_events", ["start_time"])
    op.create_index(op.f("ix_sound_events_end_time"), "sound_events", ["end_time"])
    op.create_index(op.f("ix_sound_events_file_id"), "sound_events", ["file_id"])

    # ========================================
    # SEPARATION RESULTS TABLE
    # ========================================
    op.create_table(
        "separation_results",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "task_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("audio_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "stems", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column("start_time", sa.Float(), nullable=True),
        sa.Column("end_time", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_separation_results_task_id"), "separation_results", ["task_id"])
    op.create_index(op.f("ix_separation_results_file_id"), "separation_results", ["file_id"])
    op.create_index(op.f("ix_separation_results_model_name"), "separation_results", ["model_name"])

    # ========================================
    # EXPORTS TABLE
    # ========================================
    op.create_table(
        "exports",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "collection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("collections.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("export_type", sa.String(50), nullable=False),
        sa.Column("params", postgresql.JSONB(), nullable=True),
        sa.Column("minio_key", sa.String(500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_exports_collection_id"), "exports", ["collection_id"])
    op.create_index(op.f("ix_exports_export_type"), "exports", ["export_type"])

    # ========================================
    # SYSTEM SETTINGS TABLE
    # ========================================
    op.create_table(
        "system_settings",
        sa.Column("id", sa.Integer(), nullable=False, autoincrement=True),
        sa.Column("key", sa.String(100), nullable=False, unique=True),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_system_settings_key"), "system_settings", ["key"])

    # Seed default system settings
    op.execute(
        """
        INSERT INTO system_settings (key, value, description) VALUES
            ('separation.default_model', 'sam-audio-base', 'Default SAM-Audio model size for separation tasks'),
            ('separation.chunk_duration', '25', 'Audio chunk duration in seconds for processing'),
            ('diarization.min_speakers', '1', 'Minimum number of speakers for diarization'),
            ('diarization.max_speakers', '20', 'Maximum number of speakers for diarization'),
            ('analysis.yamnet_threshold', '0.5', 'Confidence threshold for YAMNet sound event detection'),
            ('analysis.enable_bpm', 'true', 'Enable BPM detection for audio files'),
            ('analysis.enable_key', 'true', 'Enable musical key detection for audio files'),
            ('storage.default_bucket', 'openaudio', 'Default MinIO bucket for file storage')
        ON CONFLICT (key) DO NOTHING
        """
    )

    # ========================================
    # TRIGGER FUNCTION FOR UPDATED_AT
    # ========================================
    op.execute(
        """
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = CURRENT_TIMESTAMP;
            RETURN NEW;
        END;
        $$ language 'plpgsql'
        """
    )

    # Apply update triggers to all tables with updated_at column
    for table in [
        "collections",
        "audio_files",
        "tasks",
        "speakers",
        "speaker_segments",
        "overlap_regions",
        "audio_metrics",
        "sound_events",
        "separation_results",
        "exports",
        "system_settings",
    ]:
        op.execute(
            f"""
            CREATE TRIGGER update_{table}_updated_at
                BEFORE UPDATE ON {table}
                FOR EACH ROW
                EXECUTE FUNCTION update_updated_at_column()
            """
        )


def downgrade():
    """Drop all tables in reverse order of creation."""
    # Drop triggers first
    for table in [
        "system_settings",
        "exports",
        "separation_results",
        "sound_events",
        "audio_metrics",
        "overlap_regions",
        "speaker_segments",
        "speakers",
        "tasks",
        "audio_files",
        "collections",
    ]:
        op.execute(f"DROP TRIGGER IF EXISTS update_{table}_updated_at ON {table}")

    # Drop the trigger function
    op.execute("DROP FUNCTION IF EXISTS update_updated_at_column()")

    # Drop tables in reverse dependency order
    op.drop_table("system_settings")
    op.drop_table("exports")
    op.drop_table("separation_results")
    op.drop_table("sound_events")
    op.drop_table("audio_metrics")
    op.drop_table("overlap_regions")
    op.drop_table("speaker_segments")
    op.drop_table("speakers")
    op.drop_table("tasks")
    op.drop_table("audio_files")
    op.drop_table("collections")

    # Drop extensions
    op.execute('DROP EXTENSION IF EXISTS "vector"')
