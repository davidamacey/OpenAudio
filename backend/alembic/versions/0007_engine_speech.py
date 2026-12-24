"""Speakers and transcript from the audio engine, and the space of a person's voiceprint.

A run may be the engine's `diarization` or `transcription`, with its state and reason as the analysis slots
have them, so a recording without a transcript says why.

`identities.voice_space_id` is the model that made the voiceprints a centroid is the mean of. Voiceprints of
two models are not comparable, and a centroid alone does not say which it is: its speakers may have been
analysed again or deleted since. So no centroid that is there is kept: each is made again from the person's
voiceprints of one model, the one of the newest analysis among them, and gets that model as its space. That
also mends a centroid that was a mix. Somebody without a voiceprint gets no centroid and no space; the
person, the name, the notes and the links stay.

The index finds the recordings whose voiceprints are of another model than the newest.

Locks: everything is one transaction, and the application starts only after it. `analysis_runs`, `identities`
and `speakers` cannot be written meanwhile, and the first two not be read either (ACCESS EXCLUSIVE): two
checks read every run and every person, the index reads every run, and every person is written once with
an entry in the vector index. The time grows with the number of rows. Measured with 100,000 runs, 100,000
voiceprints and 10,000 people on a server with a fast disk: 4 seconds, and the same for the downgrade.

Downgrade: a finished speech run stays as a run without a slot, one that did not run goes, and the older
application's settings lose the names it does not know, and the voice measures lose who made them. The older application compares every voiceprint
with every other, so those the engine made are removed, and a centroid of such a space is made again from
the person's voiceprints that are left, or goes. What does not come back, also after another upgrade: the
engine's voiceprints (analyse those recordings again), and the centroids of before this revision, of which
some were a mix. Speakers, names, notes, links, turns and transcripts stay.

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

# Each person's centroid and its space, from the voiceprints of one model: the one of the newest analysis.
CENTROIDS = """
UPDATE identities i SET centroid = known.centroid, voice_space_id = known.space
  FROM (WITH voices AS (
          SELECT s.identity_id, s.run_id, r.model_version_id AS space, l2_normalize(s.embedding) AS voice
            FROM speakers s JOIN analysis_runs r ON r.id = s.run_id
           WHERE s.identity_id IS NOT NULL AND s.embedding IS NOT NULL
        ), newest AS (
          SELECT DISTINCT ON (identity_id) identity_id, space
            FROM voices ORDER BY identity_id, run_id DESC
        )
        SELECT p.id, m.space, m.centroid
          FROM identities p
          LEFT JOIN (SELECT v.identity_id, v.space, l2_normalize(avg(v.voice)) AS centroid
                       FROM voices v JOIN newest n USING (identity_id, space)
                      GROUP BY v.identity_id, v.space) m ON m.identity_id = p.id) known
 WHERE known.id = i.id
"""

DOWN_VOICES = (
    """
    UPDATE speakers s SET embedding = NULL FROM analysis_runs r
     WHERE r.id = s.run_id AND s.embedding IS NOT NULL
       AND r.engine_version IS NOT NULL AND r.kind = 'diarization'
    """,
    CENTROIDS,
)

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
           (value -> 'engine_steps_off') - 'diarization' - 'transcription' - 'voice')
     WHERE key = 'analysis' AND jsonb_typeof(value -> 'engine_steps_off') = 'array'
    """,
    # It takes numbers alone for the measures of a voice.
    """
    UPDATE speakers SET voice_stats = voice_stats - 'source' - 'rules_version'
     WHERE voice_stats ?| ARRAY['source', 'rules_version']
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
    op.execute(CENTROIDS)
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
    for statement in DOWN_VOICES:
        op.execute(statement)
    op.drop_index(op.f("ix_analysis_runs_current_diarization"), table_name="analysis_runs")
    op.drop_index(op.f("ix_identities_voice_space_id"), table_name="identities")
    op.drop_constraint(op.f("ck_identities_centroid_has_space"), "identities", type_="check")
    op.drop_column("identities", "voice_space_id")
    for statement in DOWN_ROWS:
        op.execute(statement)
    _slots(ANALYSIS_SLOTS)
