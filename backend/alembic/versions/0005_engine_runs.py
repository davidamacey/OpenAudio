"""What the audio engine says about a run: which analysis slot it was, how it ended and why, the engine's
version, what the model's licence allows, and the table of the windows' scores.

`analysis_runs` gets `slot`, `slot_state`, `slot_reason` and `engine_version` (null for a run made by a
Python step). A slot the engine skipped has no model, so `model_version_id` may be null, but only for a
slot that was skipped or failed. The new checks read the whole table once under a lock; it holds a few
rows per recording.

`search_key` tells the searches of one recording apart: looking for a siren must not delete what an earlier
search for a dog found, so the one current run is per recording, kind and key. It is empty for every other
kind, whose index stays as strict as it was. `run_scores` is read by its key.

Enum values are added outside the transaction (`ALTER TYPE ... ADD VALUE` cannot be used in the
transaction that adds it). `job_kind` gets `understand` and `find_sound` before the application knows
them: each comes with its handler.

Downgrade: the older application cannot read the new values, so their rows go: runs and model labels of
the new kinds, runs without a model or with a search key, and the new jobs. A label of the new layer that a person made or
edited becomes a `label`. An open step of a chain is not deleted, or its chain would wait for ever: it
becomes a measurement (as in 0004). The enum values stay (as in 0002; `IF NOT EXISTS` makes the next
upgrade safe). Score files stay on disk until their recording is deleted.

Revision ID: 0005_engine_runs
Revises: 0004_remove_synthetic
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_engine_runs"
down_revision = "0004_remove_synthetic"
branch_labels = None
depends_on = None

# Frozen value lists: never import the application's here.
ADDED_VALUES = {
    "model_task": ("sound_spans", "noise"),
    "annotation_layer": ("sound_span",),
    "job_kind": ("understand", "find_sound"),
}
SLOTS = (
    "events",
    "affect",
    "quality",
    "language",
    "audio_embed",
    "sound_spans",
    "delivery",
    "noise",
)
SLOT_STATES = ("done", "partial", "skipped", "failed")
# Codes the engine may add to: kept as it sends them, only their form is checked.
CODE = "'^[a-z][a-z0-9_-]{0,63}$'"


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


RUN_CHECKS = {
    "slot_known": _one_of("slot", SLOTS),
    "slot_state_known": _one_of("slot_state", SLOT_STATES),
    "slot_has_state": "(slot IS NULL) = (slot_state IS NULL)",
    # A reason exactly when something is missing. COALESCE: a null check passes.
    "slot_has_engine_version": "slot IS NULL OR engine_version IS NOT NULL",
    "slot_reason_when_not_done": (
        "(slot_reason IS NOT NULL) = COALESCE(slot_state <> 'done', false)"
    ),
    "slot_reason_code": f"slot_reason ~ {CODE}",
    "model_unless_not_run": (
        "model_version_id IS NOT NULL OR COALESCE(slot_state IN ('skipped', 'failed'), false)"
    ),
    # A slot without a result never replaces one that has it.
    "current_has_result": (
        "NOT is_current OR COALESCE(slot_state NOT IN ('skipped', 'failed'), true)"
    ),
}

# Rows the older application cannot read, before the columns that tell them apart go.
DOWN_ROWS = (
    "DELETE FROM annotations WHERE layer = 'sound_span' AND source = 'model'",
    "UPDATE annotations SET layer = 'label' WHERE layer = 'sound_span'",
    """
    DELETE FROM analysis_runs
     WHERE kind IN ('sound_spans', 'noise') OR model_version_id IS NULL OR search_key <> ''
    """,
    # One model may serve two tasks (the engine's prosody does delivery and noise).
    """
    UPDATE model_versions v SET task = r.kind FROM analysis_runs r
     WHERE r.model_version_id = v.id AND v.task IN ('sound_spans', 'noise')
    """,
    "DELETE FROM model_versions WHERE task IN ('sound_spans', 'noise')",
    # As in 0004: a step already sent is failed by the reaper, one not sent yet runs as a measurement.
    """
    UPDATE jobs SET status = 'running', started_at = now() - interval '1 day'
     WHERE kind IN ('understand', 'find_sound') AND parent_job_id IS NOT NULL
       AND (status IN ('running', 'cancelling') OR (status = 'queued' AND celery_id IS NOT NULL))
    """,
    """
    UPDATE jobs SET kind = 'features'
     WHERE kind IN ('understand', 'find_sound') AND parent_job_id IS NOT NULL
       AND status IN ('queued', 'running')
    """,
    "DELETE FROM jobs WHERE kind IN ('understand', 'find_sound')",
)


def _current_index(columns: list[str]) -> None:
    """At most one current run for each value of `columns`; also the lookup of that run."""
    op.drop_index(op.f("uq_analysis_runs_current"), table_name="analysis_runs")
    op.create_index(
        op.f("uq_analysis_runs_current"),
        "analysis_runs",
        columns,
        unique=True,
        postgresql_where=sa.text("is_current"),
    )


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for name, values in ADDED_VALUES.items():
            for value in values:
                op.execute(f"ALTER TYPE {name} ADD VALUE IF NOT EXISTS '{value}'")

    op.add_column("model_versions", sa.Column("licence_use", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_model_versions_licence_use_code"), "model_versions", f"licence_use ~ {CODE}"
    )
    for column in ("slot", "slot_state", "slot_reason", "engine_version"):
        op.add_column("analysis_runs", sa.Column(column, sa.Text(), nullable=True))
    op.alter_column("analysis_runs", "model_version_id", nullable=True)
    op.add_column(
        "analysis_runs",
        sa.Column("search_key", sa.Text(), server_default=sa.text("''"), nullable=False),
    )
    _current_index(["recording_id", "kind", "search_key"])
    for name, condition in RUN_CHECKS.items():
        op.create_check_constraint(op.f(f"ck_analysis_runs_{name}"), "analysis_runs", condition)

    op.create_table(
        "run_scores",
        sa.Column("run_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("labels", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("window_s", sa.Double(), nullable=False),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=True),
        sa.Column("encoding", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("encoding IN ('f16le', 'f32le')", name=op.f("ck_run_scores_encoding")),
        sa.CheckConstraint(
            "top_k BETWEEN 1 AND jsonb_array_length(labels)", name=op.f("ck_run_scores_top_k")
        ),
        # Scores row by row (every label, or the `top_k` highest); with `top_k`, the 2-byte label number
        # of each score; one 8-byte start per row.
        sa.CheckConstraint(
            "rows >= 0 AND size_bytes = rows::bigint * (CASE WHEN top_k IS NULL "
            "THEN jsonb_array_length(labels) * CASE encoding WHEN 'f16le' THEN 2 ELSE 4 END "
            "ELSE top_k * (CASE encoding WHEN 'f16le' THEN 2 ELSE 4 END + 2) END + 8)",
            name=op.f("ck_run_scores_size"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name=op.f("fk_run_scores_run_id_analysis_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", name=op.f("pk_run_scores")),
    )


def downgrade() -> None:
    op.drop_table("run_scores")
    for statement in DOWN_ROWS:
        op.execute(statement)
    for name in RUN_CHECKS:
        op.drop_constraint(op.f(f"ck_analysis_runs_{name}"), "analysis_runs", type_="check")
    op.alter_column("analysis_runs", "model_version_id", nullable=False)
    _current_index(["recording_id", "kind"])
    for column in ("search_key", "engine_version", "slot_reason", "slot_state", "slot"):
        op.drop_column("analysis_runs", column)
    op.drop_constraint(op.f("ck_model_versions_licence_use_code"), "model_versions", type_="check")
    op.drop_column("model_versions", "licence_use")
