"""add file_hash column

Revision ID: 005_file_hash
Revises: 004_new_ml_models
Create Date: 2026-02-07

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '005_file_hash'
down_revision = '004_new_ml_models'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add file_hash column to audio_files table
    op.add_column('audio_files', sa.Column('file_hash', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_audio_files_file_hash'), 'audio_files', ['file_hash'], unique=False)


def downgrade() -> None:
    # Remove file_hash column
    op.drop_index(op.f('ix_audio_files_file_hash'), table_name='audio_files')
    op.drop_column('audio_files', 'file_hash')
