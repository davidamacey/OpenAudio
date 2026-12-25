"""The four ratings of the sound (enjoyment, usefulness, complexity, production quality) from the audio engine,
as a step of its own beside the speech score.

They go in the `aes_*` columns of `quality_scores`, where this app's own model wrote them before, so a
recording has one set of ratings. Who made them is the current run of the new kind `sound_quality`: a
recording has one current run of each kind, and that of `quality` is the speech score's. A recording may now
have ratings and no speech score, so `scorer` may be null. Ratings of before keep their values and have no
such run.

The enum value is added outside the transaction (`ALTER TYPE ... ADD VALUE` cannot be used in the
transaction that adds it). Dropping NOT NULL takes a lock for a moment and reads no row.

Downgrade: the runs of the new kind go, and their model labels; the older application cannot read them. The
ratings stay: it shows them. A row without a speech score gets the name of the ratings' model as its scorer. The step
goes from the saved settings; a job that asks for it stays as it is, and fails there when somebody retries it. The
enum value stays (as in 0005; `IF NOT EXISTS` makes the next upgrade safe).

Revision ID: 0009_sound_quality
Revises: 0008_recording_loudness
Create Date: 2026-12-24
"""

from alembic import op

revision = "0009_sound_quality"
down_revision = "0008_recording_loudness"
branch_labels = None
depends_on = None

DOWN_ROWS = (
    "UPDATE quality_scores SET scorer = 'audiobox-aesthetics' WHERE scorer IS NULL",
    "DELETE FROM analysis_runs WHERE kind = 'sound_quality'",
    # One model may serve two tasks: its row takes the task of a run that is left.
    """
    UPDATE model_versions v SET task = r.kind FROM analysis_runs r
     WHERE r.model_version_id = v.id AND v.task = 'sound_quality'
    """,
    "DELETE FROM model_versions WHERE task = 'sound_quality'",
    """
    UPDATE settings SET value = jsonb_set(value, '{steps}', (value -> 'steps') - 'sound_quality')
     WHERE key = 'analysis' AND jsonb_typeof(value -> 'steps') = 'array'
    """,
    """
    UPDATE settings SET value = jsonb_set(value, '{engine_steps_off}',
           (value -> 'engine_steps_off') - 'sound_quality')
     WHERE key = 'analysis' AND jsonb_typeof(value -> 'engine_steps_off') = 'array'
    """,
)


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE model_task ADD VALUE IF NOT EXISTS 'sound_quality'")
    op.alter_column("quality_scores", "scorer", nullable=True)


def downgrade() -> None:
    for statement in DOWN_ROWS:
        op.execute(statement)
    op.alter_column("quality_scores", "scorer", nullable=False)
