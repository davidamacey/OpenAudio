"""Baseline schema: recordings, annotations, speakers, jobs (docs/design/revival_plan.md 3.2).

A fresh database only; databases of the old schema (revisions 001-006) are not upgraded.
Needs the `vchord` extension preloaded (`shared_preload_libraries=vchord`); CASCADE installs `vector`.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

# Frozen value lists: never import the application's enums here.
ENUMS = {
    "derivation": (
        "original",
        "cleaned",
        "stem",
        "residual",
        "excerpt",
        "trimmed",
        "redacted",
    ),
    "origin": ("upload", "url", "import", "derived"),
    "recording_status": ("ingesting", "ready", "failed"),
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
    ),
    "run_status": ("running", "succeeded", "failed"),
    "annotation_layer": ("speech", "speaker", "overlap", "event", "emotion", "transcript", "label"),
    "annotation_source": ("model", "model_edited", "human"),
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
    ),
    "job_status": (
        "queued",
        "running",
        "cancelling",
        "succeeded",
        "failed",
        "cancelled",
        "skipped",
    ),
    "requested_via": ("ui", "tool", "upload", "retry"),
    "output_kind": ("audio", "labels", "archive", "report"),
}


class Vector(sa.types.UserDefinedType):
    cache_ok = True

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def get_col_spec(self, **_kw: object) -> str:
        return f"vector({self.dim})"


def enum(name: str) -> postgresql.ENUM:
    return postgresql.ENUM(*ENUMS[name], name=name, create_type=False)


def bigid() -> sa.Column:
    return sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False)


def public_id() -> sa.Column:
    return sa.Column(
        "public_id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
    )


def timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def jsonb_column(name: str) -> sa.Column:
    return sa.Column(
        name,
        postgresql.JSONB(astext_type=sa.Text()),
        server_default=sa.text("'{}'::jsonb"),
        nullable=False,
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vchord CASCADE")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    bind = op.get_bind()
    for name, values in ENUMS.items():
        postgresql.ENUM(*values, name=name).create(bind, checkfirst=False)

    op.create_table(
        "collections",
        bigid(),
        public_id(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        *timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_collections")),
        sa.UniqueConstraint("public_id", name=op.f("uq_collections_public_id")),
    )
    op.create_index(
        op.f("uq_collections_lower_name"), "collections", [sa.text("lower(name)")], unique=True
    )
    # GET /collections newest first.
    op.create_index(
        op.f("ix_collections_created_at_id"),
        "collections",
        [sa.text("created_at DESC"), sa.text("id DESC")],
    )

    op.create_table(
        "model_versions",
        bigid(),
        sa.Column("model_key", sa.Text(), nullable=False),
        sa.Column("revision", sa.Text(), nullable=False),
        sa.Column("task", enum("model_task"), nullable=False),
        sa.Column("licence", sa.Text(), nullable=True),
        *timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_versions")),
        sa.UniqueConstraint("model_key", "revision", name=op.f("uq_model_versions_model_key")),
    )

    op.create_table(
        "recordings",
        bigid(),
        public_id(),
        sa.Column("parent_id", sa.BigInteger(), nullable=True),
        sa.Column("derivation", enum("derivation"), server_default="original", nullable=False),
        sa.Column("derived_by_run_id", sa.BigInteger(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("original_filename", sa.Text(), nullable=True),
        sa.Column("origin", enum("origin"), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("original_key", sa.Text(), nullable=True),
        sa.Column("canonical_key", sa.Text(), nullable=True),
        sa.Column("peaks_key", sa.Text(), nullable=True),
        sa.Column("container", sa.Text(), nullable=True),
        sa.Column("codec", sa.Text(), nullable=True),
        sa.Column("duration_s", sa.Double(), nullable=True),
        sa.Column("sample_rate", sa.Integer(), nullable=True),
        sa.Column("channels", sa.SmallInteger(), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("status", enum("recording_status"), server_default="ingesting", nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        *timestamps(),
        sa.CheckConstraint(
            "(parent_id IS NULL) = (derivation = 'original')",
            name=op.f("ck_recordings_parent_matches_derivation"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["recordings.id"],
            name=op.f("fk_recordings_parent_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recordings")),
        sa.UniqueConstraint("public_id", name=op.f("uq_recordings_public_id")),
    )
    # GET /recordings newest first.
    op.create_index(
        op.f("ix_recordings_created_at_id"),
        "recordings",
        [sa.text("created_at DESC"), sa.text("id DESC")],
    )
    # Versions of a recording; cascade delete.
    op.create_index(op.f("ix_recordings_parent_id"), "recordings", ["parent_id"])
    # Upload dedupe.
    op.create_index(
        op.f("uq_recordings_source_sha256_original"),
        "recordings",
        ["source_sha256"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NULL"),
    )
    op.create_index(op.f("ix_recordings_status"), "recordings", ["status"])
    # Name search.
    op.create_index(
        op.f("ix_recordings_name_trgm"),
        "recordings",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.create_index(op.f("ix_recordings_derived_by_run_id"), "recordings", ["derived_by_run_id"])

    op.create_table(
        "collection_recordings",
        sa.Column("collection_id", sa.BigInteger(), nullable=False),
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "added_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["collections.id"],
            name=op.f("fk_collection_recordings_collection_id_collections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_collection_recordings_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "collection_id", "recording_id", name=op.f("pk_collection_recordings")
        ),
    )
    op.create_index(
        op.f("ix_collection_recordings_recording_id"), "collection_recordings", ["recording_id"]
    )

    op.create_table(
        "jobs",
        bigid(),
        public_id(),
        sa.Column("kind", enum("job_kind"), nullable=False),
        sa.Column("status", enum("job_status"), server_default="queued", nullable=False),
        sa.Column("progress", sa.REAL(), server_default=sa.text("0"), nullable=False),
        sa.Column("recording_id", sa.BigInteger(), nullable=True),
        sa.Column("collection_id", sa.BigInteger(), nullable=True),
        sa.Column("parent_job_id", sa.BigInteger(), nullable=True),
        jsonb_column("params"),
        jsonb_column("result"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("celery_id", sa.Text(), nullable=True),
        sa.Column("deliveries", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("requested_via", enum("requested_via"), server_default="ui", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        *timestamps(),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["collections.id"],
            name=op.f("fk_jobs_collection_id_collections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_job_id"],
            ["jobs.id"],
            name=op.f("fk_jobs_parent_job_id_jobs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_jobs_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jobs")),
        sa.UniqueConstraint("public_id", name=op.f("uq_jobs_public_id")),
    )
    # GET /jobs newest first.
    op.create_index(
        op.f("ix_jobs_created_at_id"), "jobs", [sa.text("created_at DESC"), sa.text("id DESC")]
    )
    # GET /jobs?status= and the stale-queued reaper.
    op.create_index(op.f("ix_jobs_status_created_at"), "jobs", ["status", "created_at"])
    # A recording's jobs.
    op.create_index(
        op.f("ix_jobs_recording_created_at"),
        "jobs",
        ["recording_id", sa.text("created_at DESC")],
    )
    op.create_index(op.f("ix_jobs_parent_job_id"), "jobs", ["parent_job_id"])
    op.create_index(op.f("ix_jobs_collection_id"), "jobs", ["collection_id"])

    op.create_table(
        "analysis_runs",
        bigid(),
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("job_id", sa.BigInteger(), nullable=True),
        sa.Column("kind", enum("model_task"), nullable=False),
        sa.Column("model_version_id", sa.BigInteger(), nullable=False),
        jsonb_column("params"),
        sa.Column("status", enum("run_status"), server_default="running", nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        *timestamps(),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_analysis_runs_job_id_jobs"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["model_version_id"],
            ["model_versions.id"],
            name=op.f("fk_analysis_runs_model_version_id_model_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_analysis_runs_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_runs")),
    )
    # Re-run rule: one current run per (recording, kind).
    op.create_index(
        op.f("uq_analysis_runs_current"),
        "analysis_runs",
        ["recording_id", "kind"],
        unique=True,
        postgresql_where=sa.text("is_current"),
    )
    op.create_index(op.f("ix_analysis_runs_recording_id"), "analysis_runs", ["recording_id"])
    op.create_index(op.f("ix_analysis_runs_job_id"), "analysis_runs", ["job_id"])
    op.create_index(
        op.f("ix_analysis_runs_model_version_id"), "analysis_runs", ["model_version_id"]
    )
    op.create_foreign_key(
        op.f("fk_recordings_derived_by_run_id_analysis_runs"),
        "recordings",
        "analysis_runs",
        ["derived_by_run_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "identities",
        bigid(),
        public_id(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("centroid", Vector(256), nullable=True),
        sa.Column("verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        *timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_identities")),
        sa.UniqueConstraint("public_id", name=op.f("uq_identities_public_id")),
    )
    op.create_index(
        op.f("uq_identities_lower_name"), "identities", [sa.text("lower(name)")], unique=True
    )
    op.create_index(
        op.f("ix_identities_created_at_id"),
        "identities",
        [sa.text("created_at DESC"), sa.text("id DESC")],
    )
    # Speaker match against identities; default vchordrq options (lists = [], under 100k rows).
    op.create_index(
        op.f("ix_identities_centroid_vchordrq"),
        "identities",
        ["centroid"],
        postgresql_using="vchordrq",
        postgresql_ops={"centroid": "vector_cosine_ops"},
    )

    op.create_table(
        "speakers",
        bigid(),
        public_id(),
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("local_label", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=True),
        sa.Column("identity_id", sa.BigInteger(), nullable=True),
        sa.Column("embedding", Vector(256), nullable=True),
        sa.Column("speech_s", sa.Double(), server_default=sa.text("0"), nullable=False),
        sa.Column("segment_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        *timestamps(),
        sa.ForeignKeyConstraint(
            ["identity_id"],
            ["identities.id"],
            name=op.f("fk_speakers_identity_id_identities"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_speakers_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name=op.f("fk_speakers_run_id_analysis_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_speakers")),
        sa.UniqueConstraint("public_id", name=op.f("uq_speakers_public_id")),
        sa.UniqueConstraint(
            "recording_id", "run_id", "local_label", name=op.f("uq_speakers_recording_id")
        ),
    )
    op.create_index(op.f("ix_speakers_run_id"), "speakers", ["run_id"])
    op.create_index(op.f("ix_speakers_identity_id"), "speakers", ["identity_id"])
    # GET /speakers/{id}/matches.
    op.create_index(
        op.f("ix_speakers_embedding_vchordrq"),
        "speakers",
        ["embedding"],
        postgresql_using="vchordrq",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "label_classes",
        bigid(),
        public_id(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("color_index", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("hotkey", sa.String(length=1), nullable=True),
        *timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_label_classes")),
        sa.UniqueConstraint("hotkey", name=op.f("uq_label_classes_hotkey")),
        sa.UniqueConstraint("public_id", name=op.f("uq_label_classes_public_id")),
    )
    op.create_index(
        op.f("uq_label_classes_lower_name"), "label_classes", [sa.text("lower(name)")], unique=True
    )

    op.create_table(
        "annotations",
        bigid(),
        public_id(),
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("layer", enum("annotation_layer"), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=True),
        sa.Column("source", enum("annotation_source"), nullable=False),
        sa.Column("start_s", sa.Double(), nullable=False),
        sa.Column("end_s", sa.Double(), nullable=False),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("label_class_id", sa.BigInteger(), nullable=True),
        sa.Column("speaker_id", sa.BigInteger(), nullable=True),
        sa.Column("confidence", sa.REAL(), nullable=True),
        jsonb_column("attrs"),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("edited_by", sa.Text(), nullable=True),
        *timestamps(),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name=op.f("ck_annotations_confidence_range"),
        ),
        sa.CheckConstraint(
            "start_s >= 0 AND start_s < end_s", name=op.f("ck_annotations_valid_span")
        ),
        sa.ForeignKeyConstraint(
            ["label_class_id"],
            ["label_classes.id"],
            name=op.f("fk_annotations_label_class_id_label_classes"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_annotations_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name=op.f("fk_annotations_run_id_analysis_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["speaker_id"],
            ["speakers.id"],
            name=op.f("fk_annotations_speaker_id_speakers"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_annotations")),
        sa.UniqueConstraint("public_id", name=op.f("uq_annotations_public_id")),
    )
    # Annotations of a recording by layer in time order; re-run deletes.
    op.create_index(
        op.f("ix_annotations_recording_layer_start"),
        "annotations",
        ["recording_id", "layer", "start_s", "id"],
    )
    op.create_index(op.f("ix_annotations_run_id"), "annotations", ["run_id"])
    op.create_index(op.f("ix_annotations_speaker_id"), "annotations", ["speaker_id"])
    op.create_index(op.f("ix_annotations_label_class_id"), "annotations", ["label_class_id"])
    # GET /review: low-confidence model rows.
    op.create_index(
        op.f("ix_annotations_review"),
        "annotations",
        ["layer", "confidence", "id"],
        postgresql_where=sa.text("source = 'model'"),
    )
    # Label search.
    op.create_index(
        op.f("ix_annotations_label_trgm"),
        "annotations",
        ["label"],
        postgresql_using="gin",
        postgresql_ops={"label": "gin_trgm_ops"},
    )

    op.create_table(
        "transcript_words",
        bigid(),
        sa.Column("annotation_id", sa.BigInteger(), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("start_s", sa.Double(), nullable=False),
        sa.Column("end_s", sa.Double(), nullable=False),
        sa.Column("word", sa.Text(), nullable=False),
        sa.Column("confidence", sa.REAL(), nullable=True),
        sa.Column("speaker_id", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(
            ["annotation_id"],
            ["annotations.id"],
            name=op.f("fk_transcript_words_annotation_id_annotations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["speaker_id"],
            ["speakers.id"],
            name=op.f("fk_transcript_words_speaker_id_speakers"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transcript_words")),
        sa.UniqueConstraint("annotation_id", "idx", name=op.f("uq_transcript_words_annotation_id")),
    )
    op.create_index(op.f("ix_transcript_words_speaker_id"), "transcript_words", ["speaker_id"])

    op.create_table(
        "audio_features",
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=True),
        sa.Column("loudness_lufs", sa.Double(), nullable=True),
        sa.Column("true_peak_dbtp", sa.Double(), nullable=True),
        sa.Column("loudness_range_lu", sa.Double(), nullable=True),
        sa.Column("bpm", sa.Double(), nullable=True),
        sa.Column("key", sa.Text(), nullable=True),
        jsonb_column("spectral"),
        *timestamps(),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_audio_features_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_runs.id"],
            name=op.f("fk_audio_features_run_id_analysis_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("recording_id", name=op.f("pk_audio_features")),
    )
    op.create_index(op.f("ix_audio_features_run_id"), "audio_features", ["run_id"])

    op.create_table(
        "job_outputs",
        bigid(),
        public_id(),
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", enum("output_kind"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("format", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=True),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("recording_id", sa.BigInteger(), nullable=True),
        *timestamps(),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_job_outputs_job_id_jobs"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["recordings.id"],
            name=op.f("fk_job_outputs_recording_id_recordings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_outputs")),
        sa.UniqueConstraint("public_id", name=op.f("uq_job_outputs_public_id")),
    )
    op.create_index(op.f("ix_job_outputs_job_id"), "job_outputs", ["job_id"])
    op.create_index(op.f("ix_job_outputs_recording_id"), "job_outputs", ["recording_id"])

    op.create_table(
        "settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_settings")),
    )

    op.create_table(
        "audit_events",
        bigid(),
        public_id(),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("object_type", sa.Text(), nullable=False),
        sa.Column("object_id", sa.Uuid(), nullable=True),
        jsonb_column("details"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
        sa.UniqueConstraint("public_id", name=op.f("uq_audit_events_public_id")),
    )
    # GET /audit newest first.
    op.create_index(
        op.f("ix_audit_events_occurred_at_id"),
        "audit_events",
        [sa.text("occurred_at DESC"), sa.text("id DESC")],
    )
    # GET /audit?object_id=.
    op.create_index(
        op.f("ix_audit_events_object_id"),
        "audit_events",
        ["object_id", sa.text("occurred_at DESC")],
    )
    # Append-only: refuse UPDATE, DELETE and TRUNCATE (DROP TABLE in a downgrade is still allowed).
    op.execute(
        """
        CREATE FUNCTION audit_events_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events is append-only (% refused)', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER audit_events_no_change BEFORE UPDATE OR DELETE ON audit_events "
        "FOR EACH ROW EXECUTE FUNCTION audit_events_append_only()"
    )
    op.execute(
        "CREATE TRIGGER audit_events_no_truncate BEFORE TRUNCATE ON audit_events "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit_events_append_only()"
    )


def downgrade() -> None:
    op.drop_table("audit_events")
    op.execute("DROP FUNCTION audit_events_append_only()")
    for table in (
        "settings",
        "job_outputs",
        "audio_features",
        "transcript_words",
        "annotations",
        "label_classes",
        "speakers",
        "identities",
    ):
        op.drop_table(table)
    op.drop_constraint(
        op.f("fk_recordings_derived_by_run_id_analysis_runs"), "recordings", type_="foreignkey"
    )
    for table in (
        "analysis_runs",
        "jobs",
        "collection_recordings",
        "recordings",
        "model_versions",
        "collections",
    ):
        op.drop_table(table)
    bind = op.get_bind()
    for name in reversed(list(ENUMS)):
        postgresql.ENUM(name=name).drop(bind, checkfirst=False)
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
    op.execute("DROP EXTENSION IF EXISTS vchord")
    op.execute("DROP EXTENSION IF EXISTS vector")
