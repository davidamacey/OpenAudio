"""Remove fake-voice detection: its results, its speaker score, its enum values and what still names it.

What happens to stored rows. Deleted: the detector's own annotations, runs and model versions, its
jobs, and chat requests (`/v1`) for the operation `synthetic`, whose job list and status could no
longer be read. Kept: recordings and every other result; an annotation of that layer a person made or
edited becomes a `label`, without the detector's hint. Stored parameters of other jobs and the saved
analysis defaults lose the step, the option and the layer, so an old job can still be retried; a
chain's summary loses the sentences its fake-voice step wrote into it.

PostgreSQL cannot remove a value from an enum type ("Enumerated Types": "Existing values cannot be
removed from an enum type"), so each type is made again and its columns are moved to it. That rewrites
`annotations`, `analysis_runs`, `jobs` and `model_versions` with their indexes under a lock: stop the
workers first. One transaction; the tables are locked before the first change, so nothing can add a
row of a removed kind in between.

Downgrade puts back the types and an empty score column. Deleted results do not come back, and moved
labels, cleaned parameters and summaries, and steps given another kind stay as the upgrade left them.

Revision ID: 0004_remove_synthetic
Revises: 0003_job_children_order
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_remove_synthetic"
down_revision = "0003_job_children_order"
branch_labels = None
depends_on = None

# Frozen value lists before this revision, in the order of 0001 and 0002: never import the
# application's enums here.
OLD_ENUMS = {
    "model_task": (
        "vad",
        "diarization",
        "embedding",
        "events",
        "emotion",
        "transcription",
        "enhance",
        "separation",
        "features",
        "quality",
        "language",
        "audio_embedding",
        "captioning",
        "antispoof",
        "fingerprint",
        "voice",
    ),
    "annotation_layer": (
        "speech",
        "speaker",
        "overlap",
        "event",
        "emotion",
        "transcript",
        "label",
        "language",
        "caption",
        "synthetic",
    ),
    "job_kind": (
        "ingest",
        "url_import",
        "analyze",
        "vad",
        "diarization",
        "events",
        "emotion",
        "transcription",
        "features",
        "enhance",
        "separation",
        "export",
        "cluster",
        "align",
        "trim",
        "split",
        "redact",
        "batch",
        "pipeline",
        "language",
        "quality",
        "embed",
        "voice",
        "synthetic",
        "caption",
        "fingerprint",
        "find_clip",
        "ask_audio",
        "ask_text",
    ),
}
REMOVED = {"model_task": "antispoof", "annotation_layer": "synthetic", "job_kind": "synthetic"}
COLUMNS = {
    "model_task": (("model_versions", "task"), ("analysis_runs", "kind")),
    "annotation_layer": (("annotations", "layer"),),
    "job_kind": (("jobs", "kind"),),
}

LOCK = "LOCK TABLE jobs, analysis_runs, annotations, speakers, model_versions"

# Rows, children before parents.
ROWS = (
    # A chat request still bringing its audio in goes with its ingest: fail the recording, as an
    # ingest that ends without success does, so the same file can be uploaded again.
    """
    UPDATE recordings SET status = 'failed', error = 'the request was removed by an upgrade'
     WHERE status = 'ingesting' AND id IN (
       SELECT step.recording_id FROM jobs step JOIN jobs request ON request.id = step.parent_job_id
        WHERE step.kind IN ('ingest', 'url_import')
          AND step.status IN ('queued', 'running', 'cancelling')
          AND request.kind = 'pipeline' AND request.params->>'operation' = 'synthetic')
    """,
    "DELETE FROM jobs WHERE kind = 'pipeline' AND params->>'operation' = 'synthetic'",
    # A chain's summary joins its steps' summaries with spaces (`flow._join_summaries`): take out
    # exactly what its fake-voice step wrote.
    """
    UPDATE jobs chain
       SET summary = NULLIF(btrim(
             replace(' ' || chain.summary || ' ', ' ' || step.summary || ' ', ' ')), '')
      FROM jobs step
     WHERE step.parent_job_id = chain.id AND step.kind = 'synthetic' AND step.summary <> ''
       AND strpos(' ' || chain.summary || ' ', ' ' || step.summary || ' ') > 0
    """,
    # A chain moves on when a step ends, so an open fake-voice step is not deleted: its chain, and a
    # batch above, would wait for ever. It becomes a measurement (cheap, needs no other step, same
    # parameters). One not sent yet runs as that when the chain reaches it. One already sent never
    # runs: its message names a task that no longer exists, and nothing sends it again. It is dated
    # as started long ago, so the reaper fails it within minutes; the chain ends failed and can be
    # retried, and the batch goes on.
    """
    UPDATE jobs SET status = 'running', started_at = now() - interval '1 day'
     WHERE kind = 'synthetic' AND parent_job_id IS NOT NULL
       AND (status IN ('running', 'cancelling') OR (status = 'queued' AND celery_id IS NOT NULL))
    """,
    """
    UPDATE jobs SET kind = 'features'
     WHERE kind = 'synthetic' AND parent_job_id IS NOT NULL
       AND status IN ('queued', 'running')
    """,
    "DELETE FROM jobs WHERE kind = 'synthetic'",
    # A note that said something only by its layer gets the words.
    """
    UPDATE annotations SET layer = 'label', attrs = attrs - 'hint',
           label = CASE WHEN label_class_id IS NULL
                        THEN COALESCE(NULLIF(label, ''), 'synthetic voice') ELSE label END
     WHERE layer = 'synthetic' AND source <> 'model'
    """,
    "DELETE FROM annotations WHERE layer = 'synthetic'",
    "DELETE FROM analysis_runs WHERE kind = 'antispoof'",
    "DELETE FROM model_versions WHERE task = 'antispoof'",
)

# Stored parameters. A list of steps left empty gets speech detection, which ran beside the removed
# step; an export of that layer alone gets the labels, where a person's notes of it are now (an
# empty list would export every layer).
PARAMETERS = (
    """
    UPDATE jobs SET params = params #- '{options,synthetic_threshold}'
     WHERE params #> '{options,synthetic_threshold}' IS NOT NULL
    """,
    """
    UPDATE jobs SET params = params #- '{params,options,synthetic_threshold}'
     WHERE kind = 'batch' AND params #> '{params,options,synthetic_threshold}' IS NOT NULL
    """,
    """
    UPDATE settings SET value = value #- '{options,synthetic_threshold}'
     WHERE key = 'analysis' AND value #> '{options,synthetic_threshold}' IS NOT NULL
    """,
    """
    UPDATE jobs SET params = jsonb_set(params, '{steps}',
           COALESCE(NULLIF((params->'steps') - 'synthetic', '[]'), '["vad"]'))
     WHERE jsonb_typeof(params->'steps') = 'array' AND (params->'steps') ? 'synthetic'
    """,
    """
    UPDATE jobs SET params = jsonb_set(params, '{params,steps}',
           COALESCE(NULLIF((params #> '{params,steps}') - 'synthetic', '[]'), '["vad"]'))
     WHERE kind = 'batch' AND jsonb_typeof(params #> '{params,steps}') = 'array'
       AND (params #> '{params,steps}') ? 'synthetic'
    """,
    """
    UPDATE settings SET value = jsonb_set(value, '{steps}',
           COALESCE(NULLIF((value->'steps') - 'synthetic', '[]'), '["vad"]'))
     WHERE key = 'analysis' AND jsonb_typeof(value->'steps') = 'array'
       AND (value->'steps') ? 'synthetic'
    """,
    """
    UPDATE jobs SET params = jsonb_set(params, '{layers}',
           COALESCE(NULLIF((params->'layers') - 'synthetic', '[]'), '["label"]'))
     WHERE kind = 'export' AND jsonb_typeof(params->'layers') = 'array'
       AND (params->'layers') ? 'synthetic'
    """,
)


def _swap_enum(name: str, values: tuple[str, ...]) -> None:
    """Make the type again with these values and move its columns to it."""
    op.execute(f"ALTER TYPE {name} RENAME TO {name}_old")
    op.execute(postgresql.CreateEnumType(postgresql.ENUM(*values, name=name)))
    for table, column in COLUMNS[name]:
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN {column} TYPE {name} USING {column}::text::{name}"
        )
    op.execute(f"DROP TYPE {name}_old")


def upgrade() -> None:
    op.execute(LOCK)
    for statement in (*ROWS, *PARAMETERS):
        op.execute(statement)
    for name, values in OLD_ENUMS.items():
        _swap_enum(name, tuple(v for v in values if v != REMOVED[name]))
    op.drop_constraint(op.f("ck_speakers_synthetic_score_range"), "speakers", type_="check")
    op.drop_column("speakers", "synthetic_score")


def downgrade() -> None:
    op.execute(LOCK)
    op.add_column("speakers", sa.Column("synthetic_score", sa.REAL(), nullable=True))
    op.create_check_constraint(
        op.f("ck_speakers_synthetic_score_range"),
        "speakers",
        "synthetic_score IS NULL OR (synthetic_score >= 0 AND synthetic_score <= 1)",
    )
    for name, values in OLD_ENUMS.items():
        _swap_enum(name, values)
