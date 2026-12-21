"""Understanding: search windows, quality scores, matches, questions; new tasks, layers, job kinds.

docs/design/understanding_plan.md 3.2. Additive only: existing rows are untouched. Enum values are
added outside the transaction (`ALTER TYPE ... ADD VALUE` cannot be used in the transaction that adds
it) and stay on downgrade; `IF NOT EXISTS` keeps a downgrade-upgrade round trip safe.

Revision ID: 0002_understanding
Revises: 0001_baseline
Create Date: 2026-12-21
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_understanding"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

# Frozen value lists: never import the application's enums here.
ADDED_VALUES = {
    "model_task": (
        "quality",
        "language",
        "audio_embedding",
        "captioning",
        "antispoof",
        "fingerprint",
        "voice",
    ),
    "annotation_layer": ("language", "caption", "synthetic"),
    "job_kind": (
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
NEW_ENUMS = {
    "match_kind": ("duplicate", "contains", "contained_in", "overlap"),
    "ask_engine": ("listen", "read"),
}
AUDIO_EMBEDDING_DIM = 960


class Vector(sa.types.UserDefinedType):
    cache_ok = True

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def get_col_spec(self, **_kw: object) -> str:
        return f"vector({self.dim})"


def enum(name: str) -> postgresql.ENUM:
    return postgresql.ENUM(*NEW_ENUMS[name], name=name, create_type=False)


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for name, values in ADDED_VALUES.items():
            for value in values:
                op.execute(f"ALTER TYPE {name} ADD VALUE IF NOT EXISTS '{value}'")
    bind = op.get_bind()
    for name, values in NEW_ENUMS.items():
        postgresql.ENUM(*values, name=name).create(bind, checkfirst=False)

    op.create_table(
        "audio_windows",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("start_s", sa.Double(), nullable=False),
        sa.Column("end_s", sa.Double(), nullable=False),
        sa.Column("embedding", Vector(AUDIO_EMBEDDING_DIM), nullable=False),
        sa.CheckConstraint(
            "start_s >= 0 AND start_s < end_s", name=op.f("ck_audio_windows_valid_span")
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_audio_windows_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name=op.f("fk_audio_windows_run_id_analysis_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audio_windows")),
    )
    # Windows of a recording in time order (POST /search/similar averages a range of them).
    op.create_index(
        op.f("ix_audio_windows_recording_id_start_s"), "audio_windows", ["recording_id", "start_s"]
    )
    # Re-run rule deletes the previous run's windows.
    op.create_index(op.f("ix_audio_windows_run_id"), "audio_windows", ["run_id"])
    # GET /search and /v1/search: cosine top k; default vchordrq options (lists = [], < 100k rows).
    op.create_index(
        op.f("ix_audio_windows_embedding_vchordrq"),
        "audio_windows",
        ["embedding"],
        postgresql_using="vchordrq",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "quality_scores",
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=True),
        sa.Column("speech_mos", sa.REAL(), nullable=True),
        sa.Column("aes_pq", sa.REAL(), nullable=True),
        sa.Column("aes_pc", sa.REAL(), nullable=True),
        sa.Column("aes_ce", sa.REAL(), nullable=True),
        sa.Column("aes_cu", sa.REAL(), nullable=True),
        sa.Column("speech_s", sa.Double(), server_default=sa.text("0"), nullable=False),
        sa.Column("scorer", sa.Text(), nullable=False),
        sa.Column(
            "windows",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "speech_mos IS NULL OR (speech_mos >= 1 AND speech_mos <= 5)",
            name=op.f("ck_quality_scores_mos_range"),
        ),
        sa.CheckConstraint(
            "jsonb_array_length(windows) <= 1440", name=op.f("ck_quality_scores_windows_bound")
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_quality_scores_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name=op.f("fk_quality_scores_run_id_analysis_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("recording_id", name=op.f("pk_quality_scores")),
    )
    # SET NULL from analysis_runs.
    op.create_index(op.f("ix_quality_scores_run_id"), "quality_scores", ["run_id"])

    op.create_table(
        "recording_matches",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("other_recording_id", sa.BigInteger(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", enum("match_kind"), nullable=False),
        sa.Column("start_s", sa.Double(), nullable=False),
        sa.Column("end_s", sa.Double(), nullable=False),
        sa.Column("other_start_s", sa.Double(), nullable=False),
        sa.Column("other_end_s", sa.Double(), nullable=False),
        sa.Column("score", sa.REAL(), nullable=False),
        sa.CheckConstraint(
            "recording_id <> other_recording_id",
            name=op.f("ck_recording_matches_distinct_recordings"),
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_recording_matches_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["other_recording_id"],
            ["recordings.id"],
            name=op.f("fk_recording_matches_other_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name=op.f("fk_recording_matches_run_id_analysis_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recording_matches")),
        sa.UniqueConstraint(
            "recording_id",
            "other_recording_id",
            "start_s",
            name=op.f("uq_recording_matches_recording_id"),
        ),
    )
    # GET /recordings/{id}/matches and duplicate_count on recording lists.
    op.create_index(
        op.f("ix_recording_matches_recording_id_kind"),
        "recording_matches",
        ["recording_id", "kind"],
    )
    # Cascade from recordings and the clean-up when the other side is fingerprinted again.
    op.create_index(
        op.f("ix_recording_matches_other_recording_id"), "recording_matches", ["other_recording_id"]
    )
    op.create_index(op.f("ix_recording_matches_run_id"), "recording_matches", ["run_id"])

    op.create_table(
        "recording_questions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column(
            "public_id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("job_id", sa.BigInteger(), nullable=True),
        sa.Column("engine", enum("ask_engine"), nullable=False),
        sa.Column("model_version_id", sa.BigInteger(), nullable=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("start_s", sa.Double(), nullable=True),
        sa.Column("end_s", sa.Double(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "char_length(question) >= 1 AND char_length(question) <= 2000",
            name=op.f("ck_recording_questions_question_length"),
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_recording_questions_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
            name=op.f("fk_recording_questions_job_id_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["model_version_id"],
            ["model_versions.id"],
            name=op.f("fk_recording_questions_model_version_id_model_versions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recording_questions")),
        sa.UniqueConstraint("public_id", name=op.f("uq_recording_questions_public_id")),
    )
    # GET /recordings/{id}/questions, newest first, cursor (created_at, id).
    op.create_index(
        op.f("ix_recording_questions_recording_created"),
        "recording_questions",
        ["recording_id", sa.text("created_at DESC"), sa.text("id DESC")],
    )
    # The ask job writes its answer back by job; SET NULL from jobs and model_versions.
    op.create_index(op.f("ix_recording_questions_job_id"), "recording_questions", ["job_id"])
    op.create_index(
        op.f("ix_recording_questions_model_version_id"),
        "recording_questions",
        ["model_version_id"],
    )

    op.add_column(
        "speakers",
        sa.Column("voice_stats", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("speakers", sa.Column("synthetic_score", sa.REAL(), nullable=True))
    op.create_check_constraint(
        op.f("ck_speakers_synthetic_score_range"),
        "speakers",
        "synthetic_score IS NULL OR (synthetic_score >= 0 AND synthetic_score <= 1)",
    )
    op.add_column(
        "recordings",
        sa.Column("fingerprinted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("recordings", "fingerprinted_at")
    op.drop_constraint(op.f("ck_speakers_synthetic_score_range"), "speakers", type_="check")
    op.drop_column("speakers", "synthetic_score")
    op.drop_column("speakers", "voice_stats")
    for table in ("recording_questions", "recording_matches", "quality_scores", "audio_windows"):
        op.drop_table(table)
    bind = op.get_bind()
    for name in reversed(list(NEW_ENUMS)):
        postgresql.ENUM(name=name).drop(bind, checkfirst=False)
