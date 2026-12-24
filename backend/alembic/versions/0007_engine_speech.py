"""Speakers and transcript from the audio engine, and the space of a person's voiceprint.

A run may be the engine's `diarization` or `transcription`, with its state and reason as the analysis slots
have them, so a recording without a transcript says why.

`identities.voice_space_id` is the model that made the voiceprints a centroid is the mean of. Voiceprints of
two models are not comparable, and a centroid alone does not say which it is: its speakers may have been
analysed again or deleted since. An existing centroid gets the one model of its speakers. Where they have
more than one, or none is left, the centroid is a mix or unknown and goes; the person, the name, the notes
and the links stay, and the next change of the person's speakers makes a new one.

The index finds the recordings whose voiceprints are of another model than the newest.

Downgrade: a finished speech run stays as a run without a slot, one that did not run goes, and the older
application's settings lose the two names it does not know.

Revision ID: 0007_engine_speech
Revises: 0006_score_declaration
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_engine_speech"
down_revision = "0006_score_declaration"
branch_labels = None
depends_on = None

# Frozen value lists: never import the application's here.
ANALYSIS_SLOTS = (
    "events",
    "affect",
    "quality",
    "language",
    "audio_embed",
    "sound_spans",
    "delivery",
    "noise",
)
SPEECH = ("diarization", "transcription")

ONE_SPACE = """
UPDATE identities i SET voice_space_id = known.space
  FROM (SELECT s.identity_id, min(r.model_version_id) AS space
          FROM speakers s JOIN analysis_runs r ON r.id = s.run_id
         WHERE s.identity_id IS NOT NULL AND s.embedding IS NOT NULL
         GROUP BY s.identity_id
        HAVING count(DISTINCT r.model_version_id) = 1) known
 WHERE known.identity_id = i.id AND i.centroid IS NOT NULL
"""
NO_SPACE = "UPDATE identities SET centroid = NULL WHERE voice_space_id IS NULL"

DOWN_ROWS = (
    """
    DELETE FROM analysis_runs
     WHERE slot IN ('diarization', 'transcription') AND slot_state IN ('skipped', 'failed')
    """,
    """
    UPDATE analysis_runs SET slot = NULL, slot_state = NULL, slot_reason = NULL
     WHERE slot IN ('diarization', 'transcription')
    """,
    """
    UPDATE settings SET value = jsonb_set(value, '{engine_steps_off}',
           (value -> 'engine_steps_off') - 'diarization' - 'transcription')
     WHERE key = 'analysis' AND jsonb_typeof(value -> 'engine_steps_off') = 'array'
    """,
)


def _slots(names: tuple[str, ...]) -> None:
    op.drop_constraint(op.f("ck_analysis_runs_slot_known"), "analysis_runs", type_="check")
    op.create_check_constraint(
        op.f("ck_analysis_runs_slot_known"),
        "analysis_runs",
        f"slot IN ({', '.join(repr(n) for n in names)})",
    )


def upgrade() -> None:
    _slots((*ANALYSIS_SLOTS, *SPEECH))
    op.add_column("identities", sa.Column("voice_space_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_identities_voice_space_id_model_versions"),
        "identities",
        "model_versions",
        ["voice_space_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.execute(ONE_SPACE)
    op.execute(NO_SPACE)
    op.create_check_constraint(
        op.f("ck_identities_centroid_has_space"),
        "identities",
        "(centroid IS NULL) = (voice_space_id IS NULL)",
    )
    op.create_index(op.f("ix_identities_voice_space_id"), "identities", ["voice_space_id"])
    op.create_index(
        op.f("ix_analysis_runs_current_diarization"),
        "analysis_runs",
        ["id"],
        postgresql_where=sa.text("is_current AND kind = 'diarization'"),
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_analysis_runs_current_diarization"), table_name="analysis_runs")
    op.drop_index(op.f("ix_identities_voice_space_id"), table_name="identities")
    op.drop_constraint(op.f("ck_identities_centroid_has_space"), "identities", type_="check")
    op.drop_column("identities", "voice_space_id")
    for statement in DOWN_ROWS:
        op.execute(statement)
    _slots(ANALYSIS_SLOTS)
