"""Revision 0004 on a database with rows in it: fake-voice detection's own results go, everything else
stays, and what still named it (stored job parameters, the saved analysis defaults) reads and runs
again. The rows are written in plain SQL at 0003, because the models no longer know the old values."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, func, select, table, text
from sqlalchemy.orm import Session

from app.core.celery import TASK_TIME_LIMIT_S
from app.core.config import get_settings
from app.core.errors import NotFound
from app.db.enums import JobKind, JobStatus, Layer, ModelTask
from app.jobs import flow
from app.repositories import jobs as jobs_repo
from app.services import analysis_defaults, tool, work
from app.services import jobs as jobs_service
from app.workers.tasks import QUEUED_GRACE
from tests.db.conftest import alembic_config

pytestmark = pytest.mark.db

BEFORE, AFTER = "0003_job_children_order", "0004_remove_synthetic"
OPTIONS = {"event_threshold": 0.3, "vad_threshold": 0.5, "synthetic_threshold": 0.9}
STEPS = ["diarization", "synthetic", "events"]
CLEAN_OPTIONS = {"event_threshold": 0.3, "vad_threshold": 0.5}
TYPES = {"model_task": ModelTask, "annotation_layer": Layer, "job_kind": JobKind}
TABLES = (
    "job_outputs",
    "settings",
    "annotations",
    "speakers",
    "analysis_runs",
    "jobs",
    "recordings",
    "model_versions",
)


@dataclass
class Old:
    """A database at 0003, to fill with SQL, then `upgrade()`."""

    engine: Engine
    upgrade: Callable[[], None]

    def one(self, sql: str, **values: Any) -> Any:
        with self.engine.begin() as conn:
            return conn.execute(text(sql), values).scalar_one()

    def all(self, sql: str, **values: Any) -> list[Any]:
        with self.engine.connect() as conn:
            return list(conn.execute(text(sql), values).scalars())

    def recording(self, status: str = "ready") -> int:
        return self.one(
            "INSERT INTO recordings (name, origin, source_sha256, status) "
            "VALUES ('r', 'upload', :sha, CAST(:status AS recording_status)) RETURNING id",
            sha=uuid.uuid4().hex * 2,
            status=status,
        )

    def job(
        self,
        kind: str,
        params: dict[str, Any],
        *,
        rec: int | None = None,
        parent: int | None = None,
        status: str = "failed",
        sent: bool = False,
        summary: str | None = None,
    ) -> int:
        """`sent`: its message went to the broker (a queued step of a chain waits without one)."""
        return self.one(
            "INSERT INTO jobs (kind, status, params, recording_id, parent_job_id, celery_id, "
            "started_at, summary) VALUES (CAST(:kind AS job_kind), CAST(:status AS job_status), "
            "CAST(:params AS jsonb), :rec, :parent, :celery_id, "
            "CASE WHEN :status IN ('running', 'cancelling') THEN now() END, :summary) RETURNING id",
            kind=kind,
            status=status,
            params=json.dumps(params),
            rec=rec,
            parent=parent,
            celery_id=str(uuid.uuid4()) if sent else None,
            summary=summary,
        )

    def run(self, rec: int, task: str) -> int:
        version = self.one(
            "INSERT INTO model_versions (model_key, revision, task) "
            "VALUES (:key, 'r1', CAST(:task AS model_task)) RETURNING id",
            key=f"{task}-{uuid.uuid4()}",
            task=task,
        )
        return self.one(
            "INSERT INTO analysis_runs (recording_id, kind, model_version_id, status, is_current) "
            "VALUES (:rec, CAST(:task AS model_task), :version, 'succeeded', true) RETURNING id",
            rec=rec,
            task=task,
            version=version,
        )

    def note(self, rec: int, run: int | None, layer: str, source: str, label: str | None) -> int:
        return self.one(
            "INSERT INTO annotations (recording_id, run_id, layer, source, start_s, end_s, label, "
            "attrs) VALUES (:rec, :run, CAST(:layer AS annotation_layer), "
            "CAST(:source AS annotation_source), 1, 2, :label, "
            """'{"hint": "Possibly synthetic voice", "mine": 1}') RETURNING id""",
            rec=rec,
            run=run,
            layer=layer,
            source=source,
            label=label,
        )

    def params(self, job: int) -> dict[str, Any]:
        return self.one("SELECT params FROM jobs WHERE id = :id", id=job)

    def status(self, job: int) -> str:
        return self.one("SELECT status::text FROM jobs WHERE id = :id", id=job)

    def public_id(self, job: int) -> UUID:
        return self.one("SELECT public_id FROM jobs WHERE id = :id", id=job)


@pytest.fixture
def old(database_url: str) -> Iterator[Old]:
    cfg = alembic_config(database_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, BEFORE)
    engine = create_engine(database_url)
    try:
        yield Old(engine, lambda: command.upgrade(cfg, "head"))
    finally:
        engine.dispose()
        # An emptied database at head, whatever state the test left.
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")


def _counts(old: Old) -> dict[str, int]:
    with old.engine.connect() as conn:
        return {
            t: conn.execute(select(func.count()).select_from(table(t))).scalar_one() for t in TABLES
        }


def test_removal_keeps_other_rows(old: Old) -> None:
    rec = old.recording()
    vad, spoof = old.run(rec, "vad"), old.run(rec, "antispoof")
    old.job("vad", {"options": OPTIONS}, rec=rec, status="succeeded")
    old.one(
        "INSERT INTO speakers (recording_id, run_id, local_label, speech_s, synthetic_score) "
        "VALUES (:rec, :run, 'SPEAKER_00', 5, 0.9) RETURNING id",
        rec=rec,
        run=vad,
    )
    speech = old.note(rec, vad, "speech", "model", "speech")
    before = _counts(old)
    model = old.note(rec, spoof, "synthetic", "model", "possibly synthetic")
    edited = old.note(rec, spoof, "synthetic", "model_edited", "the advert")
    human = old.note(rec, None, "synthetic", "human", "robot voice")
    old.job("synthetic", {"options": OPTIONS}, rec=rec, status="succeeded")

    old.upgrade()

    after = _counts(old)
    gone = {"analysis_runs": 1, "model_versions": 1}  # the detector's own, counted in `before`
    assert after == {
        t: n - gone.get(t, 0) + (2 if t == "annotations" else 0) for t, n in before.items()
    }
    rows = old.all("SELECT id FROM annotations ORDER BY id")
    assert rows == [speech, edited, human] and model not in rows
    with old.engine.connect() as conn:
        moved = conn.execute(
            text(
                "SELECT layer::text, source::text, label, run_id, attrs FROM annotations "
                "WHERE id IN (:a, :b) ORDER BY id"
            ),
            {"a": edited, "b": human},
        ).all()
    assert [tuple(r) for r in moved] == [
        ("label", "model_edited", "the advert", None, {"mine": 1}),
        ("label", "human", "robot voice", None, {"mine": 1}),
    ]
    assert old.all("SELECT speech_s FROM speakers") == [5.0]


def test_old_job_can_be_retried(old: Old, sent: list) -> None:
    rec = old.recording()
    analyze = old.job(
        "analyze", {"steps": ["diarization", "synthetic"], "options": OPTIONS}, rec=rec
    )
    old.job("synthetic", {"options": OPTIONS}, rec=rec, parent=analyze)
    step = old.job("diarization", {"options": OPTIONS}, rec=rec, parent=analyze)
    export = {"recording_ids": [], "kind": "labels", "format": "json"}
    some = old.job("export", {**export, "layers": ["speaker", "synthetic"]}, rec=rec)
    only = old.job("export", {**export, "layers": ["synthetic"]}, rec=rec)
    every = old.job("export", {**export, "layers": None}, rec=rec)

    old.upgrade()

    assert old.params(analyze) == {"steps": ["diarization"], "options": CLEAN_OPTIONS}
    assert old.params(step) == {"options": CLEAN_OPTIONS}
    assert old.params(some)["layers"] == ["speaker"]
    # An empty list exports every layer; the person's notes of that layer are labels now.
    assert old.params(only)["layers"] == ["label"]
    assert old.params(every)["layers"] is None
    with Session(old.engine) as db:
        for job in (analyze, step, some, only, every):
            again = jobs_service.retry_job(db, old.public_id(job))
            assert again.id != old.public_id(job)
        chain = jobs_service.retry_job(db, old.public_id(analyze))
        assert [s.kind for s in chain.steps] == [JobKind.diarization]


def test_old_tool_job_and_batch(old: Old, sent: list) -> None:
    rec = old.recording()
    public = str(old.one("SELECT public_id FROM recordings WHERE id = :id", id=rec))
    fake = old.job("pipeline", {"operation": "synthetic", "params": {}}, rec=rec)
    chain = old.job("analyze", {"steps": ["synthetic"], "options": OPTIONS}, rec=rec, parent=fake)
    old.job("synthetic", {"options": OPTIONS}, rec=rec, parent=chain)
    other = old.job("pipeline", {"operation": "diarize", "params": {}}, rec=rec)
    batches = [
        old.job(
            "batch",
            {
                "operation": "analyze",
                "params": {"steps": steps, "options": OPTIONS},
                "recording_ids": [public],
            },
        )
        for steps in (["synthetic"], ["events", "synthetic"])
    ]
    old.one(
        "INSERT INTO settings (key, value) VALUES ('analysis', CAST(:v AS jsonb)) RETURNING key",
        v=json.dumps({"auto_analyze": False, "steps": ["synthetic"], "options": OPTIONS}),
    )
    gone = old.public_id(fake)

    old.upgrade()

    settings = get_settings()
    with Session(old.engine) as db:
        with pytest.raises(NotFound):
            tool.status(db, settings, gone)
        assert tool.status(db, settings, old.public_id(other)).operation == "diarize"
        listed = jobs_service.list_jobs(
            db, status=None, recording=None, kind=None, cursor=None, limit=50
        )
        assert {j.id for j in listed.items} == {old.public_id(j) for j in (other, *batches)}
        saved = analysis_defaults.load(db)
        assert saved.steps == ["vad"] and saved.auto_analyze is False
        runs = []
        for batch in batches:
            again = jobs_service.retry_job(db, old.public_id(batch))
            row = jobs_repo.by_public_id(db, again.id)
            assert row is not None
            work.expand_batch(db, row.id)
            db.commit()
            (child,) = jobs_repo.children(db, row.id)
            runs.append(child.params["steps"])
        assert runs == [["vad"], ["events"]]


def test_a_step_not_sent_yet_runs_as_a_measurement(old: Old, sent: list) -> None:
    rec = old.recording()
    chain = old.job("analyze", {"steps": STEPS, "options": OPTIONS}, rec=rec, status="running")
    first = old.job(
        "diarization", {"options": OPTIONS}, rec=rec, parent=chain, status="running", sent=True
    )
    waiting = old.job("synthetic", {"options": OPTIONS}, rec=rec, parent=chain, status="queued")
    last = old.job("events", {"options": OPTIONS}, rec=rec, parent=chain, status="queued")

    old.upgrade()

    with Session(old.engine) as db:
        for step in (first, waiting, last):
            job = flow.lock_lineage(db, step)
            assert job is not None and job.celery_id is not None
            flow.finish(db, job, JobStatus.succeeded)
            db.commit()
    assert [name for name, *_ in sent] == ["openaudio.features", "openaudio.events"]
    assert old.status(chain) == "succeeded"


@pytest.mark.parametrize("state", ["queued", "running", "cancelling"])
def test_a_step_already_sent_is_failed_by_the_reaper(old: Old, sent: list, state: str) -> None:
    """Its message names a task that no longer exists, so no worker ever ends it. The reaper must,
    even when every queue is busy (no idle queue), and the batch above must end too."""
    rec = old.recording()
    batch = old.job(
        "batch",
        {"operation": "analyze", "params": {"steps": STEPS}, "recording_ids": []},
        status="running",
    )
    chain = old.job(
        "analyze", {"steps": STEPS, "options": OPTIONS}, rec=rec, parent=batch, status="running"
    )
    old.job("diarization", {"options": OPTIONS}, rec=rec, parent=chain, status="succeeded")
    step = old.job(
        "synthetic", {"options": OPTIONS}, rec=rec, parent=chain, status=state, sent=True
    )
    last = old.job("events", {"options": OPTIONS}, rec=rec, parent=chain, status="queued")

    old.upgrade()

    with Session(old.engine) as db:
        reaped = flow.reap_stale(
            db,
            queued_for=QUEUED_GRACE,
            running_for=timedelta(seconds=TASK_TIME_LIMIT_S + 600),
            idle_queues=set(),
        )
    assert reaped == 1
    assert [old.status(j) for j in (step, last, chain, batch)] == [
        "failed",
        "skipped",
        "failed",
        "failed",
    ]
    with Session(old.engine) as db:
        again = jobs_service.retry_job(db, old.public_id(chain))
    assert [s.kind for s in again.steps] == [JobKind.diarization, JobKind.events]


@pytest.mark.parametrize("kind", ["ingest", "url_import"])
def test_a_recording_still_arriving_for_a_deleted_request_can_be_uploaded_again(
    old: Old, kind: str
) -> None:
    states = ("queued", "running", "cancelling")
    for state in states:
        request = old.job("pipeline", {"operation": "synthetic", "params": {}}, status="running")
        old.job(kind, {}, rec=old.recording("ingesting"), parent=request, status=state)
    # This one's ingest failed long ago, and the file is on its way in again by another job.
    live = old.recording("ingesting")
    ended = old.job("pipeline", {"operation": "synthetic", "params": {}})
    old.job(kind, {}, rec=live, parent=ended, status="failed")
    again = old.job("ingest", {"analyze": False}, rec=live, status="running", sent=True)

    old.upgrade()

    assert old.all("SELECT status::text FROM recordings ORDER BY id") == [
        *["failed"] * len(states),
        "ingesting",
    ]
    assert old.status(again) == "running"


def test_a_chain_summary_loses_only_the_hint(old: Old) -> None:
    rec = old.recording()
    hint = "Ann: Possibly synthetic voice (score 0.91). Treat this as a hint, not proof."
    params = {"steps": STEPS, "options": OPTIONS}
    chains = [
        old.job("analyze", params, rec=rec, summary=text_)
        for text_ in (f"2 speakers. {hint} 3 events.", f"2 speakers. {hint}", hint, "2 speakers.")
    ]
    for chain in chains:
        old.job("synthetic", {"options": OPTIONS}, rec=rec, parent=chain, summary=hint)
    other = old.job("analyze", params, rec=rec, summary="Synthetic drums. 1 event.")
    old.upgrade()
    assert old.all("SELECT summary FROM jobs ORDER BY id") == [
        "2 speakers. 3 events.",
        "2 speakers.",
        None,
        "2 speakers.",
        "Synthetic drums. 1 event.",
    ]
    assert old.status(other) == "failed"


def test_notes_a_person_made_keep_their_meaning(old: Old) -> None:
    rec = old.recording()
    spoof = old.run(rec, "antispoof")
    group = old.one(
        "INSERT INTO label_classes (name) VALUES (:n) RETURNING id", n=str(uuid.uuid4())
    )
    blank = old.note(rec, None, "synthetic", "human", None)
    classed = old.note(rec, None, "synthetic", "human", None)
    old.one(
        "UPDATE annotations SET label_class_id = :g WHERE id = :id RETURNING id",
        g=group,
        id=classed,
    )
    moved = old.note(rec, spoof, "event", "model_edited", "doorbell")
    old.upgrade()
    with old.engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, layer::text, label, run_id FROM annotations ORDER BY id")
        ).all()
    assert [tuple(r) for r in rows] == [
        (blank, "label", "synthetic voice", None),
        (classed, "label", None, None),
        (moved, "event", "doorbell", None),
    ]


def test_other_parameters_are_left_alone(old: Old) -> None:
    rec = old.recording()
    stored = [
        ("separation", {"prompt": "synthetic drums", "size": "small"}),
        ("analyze", {"steps": None}),
        ("analyze", {"steps": "synthetic"}),
        ("export", {"layers": None, "kind": "labels"}),
        ("batch", {"operation": "clean", "params": {}}),
        ("batch", {"operation": "separate", "params": {"prompt": "synthetic"}}),
        ("batch", {"operation": "analyze", "params": {"steps": None}}),
        ("batch", {"operation": "analyze", "params": None}),
        ("pipeline", {"operation": "separate", "params": {"prompt": "synthetic"}}),
    ]
    jobs = [old.job(kind, params, rec=rec) for kind, params in stored]
    for key, value in (("analysis", {"steps": None}), ("other", {"steps": ["synthetic"]})):
        old.one(
            "INSERT INTO settings (key, value) VALUES (:k, CAST(:v AS jsonb)) RETURNING key",
            k=key,
            v=json.dumps(value),
        )
    old.upgrade()
    assert [old.params(j) for j in jobs] == [params for _, params in stored]
    assert old.all("SELECT value FROM settings ORDER BY key") == [
        {"steps": None},
        {"steps": ["synthetic"]},
    ]


def test_no_enum_value_left(old: Old) -> None:
    old.upgrade()
    for name, enum in TYPES.items():
        values = old.all(f"SELECT unnest(enum_range(NULL::{name}))::text")
        assert values == [m.value for m in enum], name
    # Every column of a type made again was moved to it: the old types are gone.
    left = old.all("SELECT typname::text FROM pg_type WHERE typname LIKE '%\\_old'")
    assert left == []
    users = old.all(
        "SELECT table_name || '.' || column_name FROM information_schema.columns "
        "WHERE udt_name IN ('model_task', 'annotation_layer', 'job_kind') ORDER BY 1"
    )
    assert users == ["analysis_runs.kind", "annotations.layer", "jobs.kind", "model_versions.task"]


def test_the_indexes_of_the_changed_columns_are_rebuilt(old: Old) -> None:
    named = (
        "SELECT indexrelid::regclass::text || ' ' || pg_get_indexdef(indexrelid) FROM pg_index "
        "WHERE indisvalid AND indrelid IN ('jobs'::regclass, 'annotations'::regclass, "
        "'analysis_runs'::regclass, 'model_versions'::regclass, 'speakers'::regclass) ORDER BY 1"
    )
    before = old.all(named)
    assert any("uq_analysis_runs_current" in i and "WHERE is_current" in i for i in before)
    assert any("ix_annotations_review" in i and "WHERE" in i for i in before)
    old.upgrade()
    assert old.all(named) == before


def test_down_and_up_again_keeps_the_rows(old: Old, database_url: str) -> None:
    rec = old.recording()
    run = old.run(rec, "vad")
    old.note(rec, run, "speech", "model", "speech")
    old.one(
        "INSERT INTO speakers (recording_id, run_id, local_label, synthetic_score) "
        "VALUES (:rec, :run, 'SPEAKER_00', 0.9) RETURNING id",
        rec=rec,
        run=run,
    )
    old.job("voice", {"options": OPTIONS}, rec=rec)
    old.upgrade()
    after = _counts(old)
    cfg = alembic_config(database_url)
    command.downgrade(cfg, BEFORE)
    assert _counts(old) == after
    assert "synthetic" in old.all("SELECT unnest(enum_range(NULL::annotation_layer))::text")
    assert old.all("SELECT synthetic_score FROM speakers") == [None]
    old.upgrade()
    assert _counts(old) == after
