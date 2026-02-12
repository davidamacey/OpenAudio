"""Add settings keys for full settings API

Renames misaligned keys from the baseline seed and adds all missing keys
needed by the GET/PUT /api/v1/settings endpoints.

Revision ID: 002_settings_keys
Revises: 001_baseline
Create Date: 2026-02-06
"""

from alembic import op

revision = "002_settings_keys"
down_revision = "001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Rename keys seeded in 001 that don't match the settings API schema
    op.execute(
        """
        UPDATE system_settings
        SET key = 'event_detection.confidence_threshold'
        WHERE key = 'analysis.yamnet_threshold'
        """
    )
    op.execute(
        """
        UPDATE system_settings
        SET key = 'separation.model', value = 'sam_audio'
        WHERE key = 'separation.default_model'
        """
    )

    # Add all keys required by the settings API that don't already exist
    op.execute(
        """
        INSERT INTO system_settings (key, value, description) VALUES
            ('diarization.enabled', 'true', 'Enable speaker diarization'),
            ('event_detection.enabled', 'true', 'Enable sound event detection'),
            ('separation.enabled', 'true', 'Enable audio source separation'),
            ('separation.sam_model_size', 'base', 'SAM Audio model size (small, base, large)'),
            ('enhancement.enabled', 'false', 'Enable audio enhancement'),
            ('enhancement.noise_reduction', '0.5', 'Noise reduction level (0.0-1.0)'),
            ('audio.sample_rate', '16000', 'Audio processing sample rate'),
            ('audio.channels', '1', 'Audio processing channels (1=mono, 2=stereo)'),
            ('audio.chunk_duration', '30', 'Audio chunk duration in seconds'),
            ('export.format', 'wav', 'Default export format'),
            ('export.sample_rate', '44100', 'Default export sample rate'),
            ('export.bit_depth', '16', 'Default export bit depth'),
            ('gpu.use_fp16', 'true', 'Use FP16 half precision'),
            ('gpu.use_bf16', 'false', 'Use BF16 precision (requires Ampere+ GPU)'),
            ('gpu.memory_fraction', '0.9', 'Max fraction of GPU memory to use'),
            ('analysis.enable_loudness', 'true', 'Enable loudness analysis')
        ON CONFLICT (key) DO NOTHING
        """
    )


def downgrade() -> None:
    # Revert renamed keys
    op.execute(
        """
        UPDATE system_settings
        SET key = 'analysis.yamnet_threshold'
        WHERE key = 'event_detection.confidence_threshold'
        """
    )
    op.execute(
        """
        UPDATE system_settings
        SET key = 'separation.default_model', value = 'sam-audio-base'
        WHERE key = 'separation.model'
        """
    )

    # Remove keys added by this migration
    op.execute(
        """
        DELETE FROM system_settings WHERE key IN (
            'diarization.enabled',
            'event_detection.enabled',
            'separation.enabled',
            'separation.sam_model_size',
            'enhancement.enabled',
            'enhancement.noise_reduction',
            'audio.sample_rate',
            'audio.channels',
            'audio.chunk_duration',
            'export.format',
            'export.sample_rate',
            'export.bit_depth',
            'gpu.use_fp16',
            'gpu.use_bf16',
            'gpu.memory_fraction',
            'analysis.enable_loudness'
        )
        """
    )
