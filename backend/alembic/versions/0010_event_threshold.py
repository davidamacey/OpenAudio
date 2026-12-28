"""A sound event threshold of 0.3 that nobody chose is taken out: null, so that each sound has the one the audio
engine measured for it.

Until now 0.3 was the default, and one number for all sounds took the place of the engine's. The Settings page
sent the whole form with every save, so a saved 0.3 says only that somebody saved something. Whether it was
wanted cannot be told from the row. It can be told from the default: who wanted another threshold than the one
there was moved the slider, and has another number. So 0.3 goes and every other number stays. This is done once, here,
and not when the settings are read, so 0.3 can be chosen from now on.

Jobs have the options they were queued with, the default among them, and a retry uses them again: the same is done
to those that did not succeed. One that succeeded cannot be retried and keeps what it was asked. The runs keep
their threshold too: it is the one their events were found at.

Downgrade: the older application reads a number only, so every null becomes 0.3, and a batch without options of
its own (`options` null) loses the key, which means the same there.

Revision ID: 0010_event_threshold
Revises: 0009_sound_quality
Create Date: 2026-12-28
"""

from alembic import op

revision = "0010_event_threshold"
down_revision = "0009_sound_quality"
branch_labels = None
depends_on = None

# A numeric comparison: jsonb numbers are equal whatever their trailing zeros.
SETTINGS = """
    UPDATE settings SET value = jsonb_set(value, '{options,event_threshold}', '%(new)s')
     WHERE key = 'analysis' AND value #> '{options,event_threshold}' = '%(old)s'
"""
JOBS = """
    UPDATE jobs SET params = jsonb_set(params, '{options,event_threshold}', '%(new)s')
     WHERE params #> '{options,event_threshold}' = '%(old)s'
"""
BATCHES = """
    UPDATE jobs SET params = jsonb_set(params, '{params,options,event_threshold}', '%(new)s')
     WHERE kind = 'batch' AND params #> '{params,options,event_threshold}' = '%(old)s'
"""
MAY_RUN = " AND status <> 'succeeded'"


def upgrade() -> None:
    values = {"old": "0.3", "new": "null"}
    op.execute(SETTINGS % values)
    op.execute(JOBS % values + MAY_RUN)
    op.execute(BATCHES % values + MAY_RUN)


def downgrade() -> None:
    values = {"old": "null", "new": "0.3"}
    for statement in (SETTINGS, JOBS, BATCHES):
        op.execute(statement % values)
    op.execute(
        "UPDATE jobs SET params = params #- '{params,options}' "
        "WHERE kind = 'batch' AND params #> '{params,options}' = 'null'"
    )
