"""Revision 0005 and the rows of engine runs: what the database accepts, whose files a new run returns,
and what an upgrade and a downgrade do to a database with rows in it."""

from __future__ import annotations

import struct
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from sqlalchemy import CheckConstraint, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.enums import ModelTask, RunStatus
from app.db.models import AnalysisRun, ModelVersion, Recording, RunScores
from app.engine._gen import engine_pb2 as pb
from app.repositories import analysis as repo
from app.repositories import recordings as rec_repo
from app.repositories import run_scores
from app.repositories.analysis import SlotOutcome
from app.services import recordings
from app.storage.base import remove_files
from app.storage.local import LocalStorage
from app.storage.scores import StoredScores, read_scores, write_scores
from tests.db import factories
from tests.db.conftest import alembic_config
from tests.db.old_database import Old, database_at
from tests.db.test_query_plans import plan_of

pytestmark = pytest.mark.db

BEFORE, HERE = "0004_remove_synthetic", "0005_engine_runs"
DONE = SlotOutcome("events", "done", None, "0.8.0")


@pytest.fixture
def store(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path / "media")


def _scores(store: LocalStorage, rec: Recording, tmp: Path, windows: int = 3) -> StoredScores:
    numbers = [n / 100 for n in range(windows * 2)]
    return write_scores(
        store,
        rec.public_id,
        tmp,
        labels=["Speech", "Dog"],
        start_s=[float(n) for n in range(windows)],
        window_s=1.0,
        encoding="f32le",
        values=struct.pack(f"<{windows * 2}f", *numbers),
    )


def _run(db: Session, rec: Recording, outcome: SlotOutcome | None, *, model: bool = True) -> Any:
    kind = ModelTask.events
    mv = repo.model_version_id(db, "atst", "r1", kind, "MIT", "any") if model else None
    return repo.start_run(
        db,
        recording_id=rec.id,
        job_id=None,
        kind=kind,
        model_version_id=mv,
        params={},
        outcome=outcome,
    )


def test_a_run_keeps_what_the_engine_said(db: Session) -> None:
    rec = factories.recording(db)
    report = pb.AnalysisSlotReport(
        slot="events",
        state=pb.ANALYSIS_SLOT_STATE_PARTIAL,
        reason="result_too_large",
        model=pb.AnalysisModel(
            id="atst", revision="abc", license="CC-BY-NC-4.0", licence_use="non-commercial"
        ),
    )
    model = report.model
    mv = repo.model_version_id(
        db, model.id, model.revision, ModelTask.events, model.license, model.licence_use
    )
    state = pb.AnalysisSlotState.Name(report.state).removeprefix("ANALYSIS_SLOT_STATE_").lower()
    run = repo.start_run(
        db,
        recording_id=rec.id,
        job_id=None,
        kind=ModelTask.events,
        model_version_id=mv,
        params={},
        outcome=SlotOutcome(report.slot, state, report.reason, "0.8.0"),
    )
    db.expire_all()
    got = db.get_one(AnalysisRun, run.id)
    assert (got.slot, got.slot_state, got.slot_reason, got.engine_version) == (
        "events",
        "partial",
        "result_too_large",
        "0.8.0",
    )
    version = db.get_one(ModelVersion, mv)
    assert (version.revision, version.licence, version.licence_use) == (
        "abc",
        "CC-BY-NC-4.0",
        "non-commercial",
    )


def test_a_model_stored_by_a_python_step_learns_what_its_licence_allows(db: Session) -> None:
    def version(use: str | None) -> int:
        return repo.model_version_id(db, "m", "r", ModelTask.events, "MIT", use)

    first = version(None)
    assert [version("any"), version(None)] == [first, first]
    assert db.scalar(select(ModelVersion.licence_use).where(ModelVersion.id == first)) == "any"


@pytest.mark.parametrize("state", ["skipped", "failed"])
def test_a_slot_that_did_not_run_has_a_reason_and_no_model(db: Session, state: str) -> None:
    rec = factories.recording(db)
    good = _run(db, rec, DONE)
    repo.make_current(db, good.id)
    missing = _run(db, rec, SlotOutcome("events", state, "not_installed", "0.8.0"), model=False)
    repo.fail_run(db, missing.id)
    db.expire_all()
    assert (missing.status, missing.slot_reason) == (RunStatus.failed, "not_installed")
    current = repo.current_run(db, rec.id, ModelTask.events)
    assert current is not None and current.id == good.id
    with pytest.raises(IntegrityError, match="ck_analysis_runs_current_has_result"):
        repo.make_current(db, missing.id)


@pytest.mark.parametrize(
    ("outcome", "model", "check"),
    [
        (None, False, "model_unless_not_run"),
        (DONE, False, "model_unless_not_run"),
        (SlotOutcome("events", "partial", "busy", "1"), False, "model_unless_not_run"),
        (SlotOutcome("events", "skipped", None, "1"), True, "slot_reason_when_not_done"),
        (SlotOutcome("events", "done", "busy", "1"), True, "slot_reason_when_not_done"),
        (SlotOutcome("events", "failed", "", "1"), True, "slot_reason_code"),
        (SlotOutcome("events", "unspecified", "busy", "1"), True, "slot_state_known"),
        (SlotOutcome("synthetic", "done", None, "1"), True, "slot_known"),
    ],
)
def test_a_run_that_hides_what_is_missing_is_refused(
    db: Session, outcome: SlotOutcome | None, model: bool, check: str
) -> None:
    rec = factories.recording(db)
    with pytest.raises(IntegrityError, match=f"ck_analysis_runs_{check}"):
        _run(db, rec, outcome, model=model)


def test_retired_run_returns_its_file(
    committed: Callable[[], Session], store: LocalStorage, tmp_path: Path
) -> None:
    """The key comes back and the file stays until the commit: after a rollback the old run is still
    current and can still be read."""
    db = committed()
    rec = factories.recording(db)
    old, new = _run(db, rec, DONE), _run(db, rec, None)  # a Python step can retire an engine run
    stored = _scores(store, rec, tmp_path)
    run_scores.add(db, old.id, stored)
    assert repo.make_current(db, old.id) == []
    db.commit()
    rec_id, new_id = rec.id, new.id

    assert repo.make_current(db, new_id) == [stored.storage_key]
    db.rollback()
    found = run_scores.of_current(db, rec_id, ModelTask.events)
    assert found == stored
    assert read_scores(store, stored)[0].tolist() == [0.0, 1.0, 2.0]

    retired = repo.make_current(db, new_id)
    db.commit()
    assert remove_files(store, retired) == [] and not store.exists(stored.storage_key)
    assert run_scores.of_current(db, rec_id, ModelTask.events) is None
    assert db.scalars(select(RunScores.run_id).where(RunScores.run_id == old.id)).all() == []
    assert repo.make_current(db, new_id) == []  # itself is not retired


def test_scores_go_with_the_recording(
    committed: Callable[[], Session], store: LocalStorage, tmp_path: Path
) -> None:
    db = committed()
    rec = factories.recording(db)
    run = _run(db, rec, DONE)
    stored = _scores(store, rec, tmp_path)
    run_scores.add(db, run.id, stored)
    db.commit()
    run_id = run.id
    assert store.exists(stored.storage_key)
    done = recordings.delete_recordings(db, store, [rec.public_id])
    assert (done.deleted, done.files_left) == (1, 0)
    assert not store.exists(stored.storage_key)
    assert db.get(RunScores, run_id) is None


@pytest.mark.parametrize("wrong", [{"rows": 2}, {"encoding": "f16le"}, {"labels": ["Speech"]}])
def test_a_row_that_does_not_fit_its_file_is_refused(
    db: Session, store: LocalStorage, tmp_path: Path, wrong: dict[str, Any]
) -> None:
    rec = factories.recording(db)
    run = _run(db, rec, DONE)
    stored = _scores(store, rec, tmp_path)
    with pytest.raises(IntegrityError, match="ck_run_scores_size"):
        run_scores.add(db, run.id, StoredScores(**{**vars(stored), **wrong}))


def test_the_current_run_and_its_scores_are_found_by_their_index(
    db: Session, store: LocalStorage, tmp_path: Path
) -> None:
    """The partial index answers `WHERE is_current` and not `IS true`, which the planner does not take
    for the same condition: it then reads every run the recording ever had."""
    recs = [factories.recording(db) for _ in range(40)]
    for rec in recs:
        run = _run(db, rec, DONE)
        run_scores.add(db, run.id, _scores(store, rec, tmp_path))
        repo.make_current(db, run.id)
        # A history, so that the index of the current run is clearly the cheapest.
        db.add_all(
            AnalysisRun(
                recording_id=rec.id,
                kind=ModelTask.events,
                model_version_id=run.model_version_id,
                status=RunStatus.succeeded,
                started_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=n),
            )
            for n in range(50)
        )
    db.flush()
    db.execute(text("ANALYZE analysis_runs, run_scores"))
    lookups: dict[str, Callable[[], object]] = {
        "scores": lambda: run_scores.of_current(db, recs[7].id, ModelTask.events),
        "run": lambda: repo.current_run(db, recs[7].id, ModelTask.events),
        "page": lambda: rec_repo.current_analyses(db, [r.id for r in recs[:3]]),
    }
    plans = {name: plan_of(db, lookup) for name, lookup in lookups.items()}
    assert [n for n, plan in plans.items() if "uq_analysis_runs_current" not in plan] == []
    assert [n for n, plan in plans.items() if "Seq Scan" in plan] == []
    assert "pk_run_scores" in plans["scores"]


# --- a database with rows in it ------------------------------------------------------------------


@pytest.fixture
def old(database_url: str) -> Iterator[Old]:
    with database_at(database_url, BEFORE) as database:
        yield database


def test_the_upgrade_keeps_old_runs_and_says_nothing_about_them(old: Old) -> None:
    rec = old.recording()
    run = old.run(rec, "events")
    note = old.note(rec, run, "event", "model", "dog")
    old.upgrade()
    assert old.all("SELECT id FROM analysis_runs") == [run]
    assert old.all("SELECT id FROM annotations") == [note]
    assert old.all(
        "SELECT num_nonnulls(slot, slot_state, slot_reason, engine_version) FROM analysis_runs"
    ) == [0]
    assert old.all("SELECT licence_use FROM model_versions") == [None]


def _slot_run(old: Old, rec: int, kind: str, slot: str, state: str, model: int | None) -> int:
    return old.one(
        "INSERT INTO analysis_runs (recording_id, kind, model_version_id, slot, slot_state, "
        "slot_reason) VALUES (:rec, CAST(:kind AS model_task), :model, :slot, :state, "
        "CASE WHEN :state <> 'done' THEN 'busy' END) RETURNING id",
        rec=rec,
        kind=kind,
        model=model,
        slot=slot,
        state=state,
    )


def test_down_and_up_again_leaves_only_what_the_older_application_can_read(
    old: Old, database_url: str
) -> None:
    rec = old.recording()
    events = old.run(rec, "events")
    old.upgrade()
    prosody = old.one(
        "INSERT INTO model_versions (model_key, revision, task) "
        "VALUES ('ot-prosody', '1', 'noise') RETURNING id"
    )
    voice = _slot_run(old, rec, "voice", "delivery", "done", prosody)
    _slot_run(old, rec, "noise", "noise", "done", prosody)
    finder = old.one(
        "INSERT INTO model_versions (model_key, revision, task) "
        "VALUES ('finder', '1', 'sound_spans') RETURNING id"
    )
    spans = _slot_run(old, rec, "sound_spans", "sound_spans", "done", finder)
    _slot_run(old, rec, "emotion", "affect", "skipped", None)
    old.note(rec, spans, "sound_span", "model", "dog")
    mine = old.note(rec, None, "sound_span", "human", "cat")
    chain = old.job("analyze", {}, rec=rec, status="running")
    sent = old.job("understand", {}, rec=rec, parent=chain, status="queued", sent=True)
    unsent = old.job("find_sound", {}, rec=rec, parent=chain, status="queued")
    old.job("understand", {}, rec=rec, parent=chain, status="succeeded")
    old.job("find_sound", {}, rec=rec)

    cfg = alembic_config(database_url)
    command.downgrade(cfg, BEFORE)
    assert old.all("SELECT id FROM analysis_runs ORDER BY id") == [events, voice]
    assert old.all("SELECT task::text FROM model_versions ORDER BY id") == ["events", "voice"]
    assert old.all("SELECT id || ' ' || layer FROM annotations") == [f"{mine} label"]
    assert old.all("SELECT kind::text FROM jobs ORDER BY id") == ["analyze", "features", "features"]
    assert (old.status(sent), old.status(unsent)) == ("running", "queued")
    assert old.all(
        "SELECT started_at < now() - interval '20 hours' FROM jobs WHERE id = :id", id=sent
    )
    assert old.all(
        "SELECT is_nullable FROM information_schema.columns "
        "WHERE table_name = 'analysis_runs' AND column_name = 'model_version_id'"
    ) == ["NO"]
    # The step below makes the types again: a row left with a new value would stop it.
    command.downgrade(cfg, "0003_job_children_order")
    old.upgrade()
    assert old.all("SELECT id FROM analysis_runs ORDER BY id") == [events, voice]


def test_the_models_state_the_checks_of_the_migration(db: Session) -> None:
    """`alembic check` does not compare check constraints: a model that says something else than the
    database would go unseen."""
    in_database = dict(
        db.execute(
            text(
                "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE contype = 'c' "
                "AND conrelid IN ('analysis_runs'::regclass, 'run_scores'::regclass, "
                "'model_versions'::regclass)"
            )
        ).all()
    )
    tables = [AnalysisRun.__table__, RunScores.__table__, ModelVersion.__table__]
    in_models = {}
    for source in tables:
        db.execute(text(f"CREATE TEMP TABLE copy_{source.name} (LIKE {source.name})"))
        for check in (c for c in source.constraints if isinstance(c, CheckConstraint)):
            db.execute(
                text(
                    f"ALTER TABLE copy_{source.name} ADD CONSTRAINT {check.name} CHECK ({check.sqltext})"
                )
            )
            in_models[str(check.name)] = db.execute(
                text(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE conrelid = to_regclass(:t) AND conname = :c"
                ),
                {"t": f"copy_{source.name}", "c": str(check.name)},
            ).scalar_one()
    assert len(in_models) == 10 and in_models == in_database
