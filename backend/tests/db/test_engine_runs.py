"""Revision 0005 and the rows of engine runs: what the database accepts, whose files a new run returns,
and what an upgrade and a downgrade do to a database with rows in it."""

from __future__ import annotations

import struct
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from sqlalchemy import CheckConstraint, select, text, update
from sqlalchemy.exc import IntegrityError, NoResultFound
from sqlalchemy.orm import Session

from app.db.enums import Layer, ModelTask, RunStatus, Source
from app.db.models import AnalysisRun, Annotation, ModelVersion, Recording, RunScores
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_result import score_declaration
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
from tests.engine.analysis_samples import event_table

pytestmark = pytest.mark.db

BEFORE, HERE = "0004_remove_synthetic", "0005_engine_runs"
DONE = SlotOutcome("events", "done", None)


@pytest.fixture
def store(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path / "media")


def _scores(
    store: LocalStorage, rec: Recording, tmp: Path, windows: int = 3, declared: Any = None
) -> StoredScores:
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
        declared=declared,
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
        engine_version="0.8.0" if outcome else None,
    )


def test_a_run_keeps_what_the_engine_said(db: Session) -> None:
    rec = factories.recording(db)
    report = pb.AnalysisSlotReport(
        slot="events",
        state=pb.ANALYSIS_SLOT_STATE_PARTIAL,
        reason="result_too_large",
        model=pb.AnalysisModel(
            id="atst", revision="abc", licence="CC-BY-NC-4.0", licence_use="non-commercial"
        ),
    )
    model = report.model
    mv = repo.model_version_id(
        db, model.id, model.revision, ModelTask.events, model.licence, model.licence_use
    )
    state = pb.AnalysisSlotState.Name(report.state).removeprefix("ANALYSIS_SLOT_STATE_").lower()
    run = repo.start_run(
        db,
        recording_id=rec.id,
        job_id=None,
        kind=ModelTask.events,
        model_version_id=mv,
        params={},
        outcome=SlotOutcome(report.slot, state, report.reason),
        engine_version="0.8.0",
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


def test_the_engine_corrects_a_stored_licence_and_a_python_step_does_not(db: Session) -> None:
    """The engine corrects a licence without a new revision of the model."""

    def stored(licence: str, use: str | None) -> tuple[Any, ...]:
        mv = repo.model_version_id(db, "m", "r", ModelTask.events, licence, use)
        columns = (ModelVersion.id, ModelVersion.licence, ModelVersion.licence_use)
        return tuple(db.execute(select(*columns).where(ModelVersion.id == mv)).one())

    first, *_ = stored("MIT", None)
    assert stored("MIT", "any") == (first, "MIT", "any")
    assert stored("MIT", "research-only") == (first, "MIT", "research-only")
    assert stored("CC-BY-NC-4.0", "research-only") == (first, "CC-BY-NC-4.0", "research-only")
    assert stored("MIT", None) == (first, "CC-BY-NC-4.0", "research-only")


def test_an_engine_run_without_a_slot_has_its_version(db: Session) -> None:
    rec = factories.recording(db)
    mv = repo.model_version_id(db, "sam", "r1", ModelTask.separation, "SAM", "custom-terms")
    run = repo.start_run(
        db,
        recording_id=rec.id,
        job_id=None,
        kind=ModelTask.separation,
        model_version_id=mv,
        params={},
        engine_version="0.8.0",
    )
    repo.make_current(db, run.id)
    db.expire_all()
    assert (run.engine_version, run.slot, run.is_current) == ("0.8.0", None, True)


@pytest.mark.parametrize("state", ["skipped", "failed"])
def test_a_slot_that_failed_may_name_its_model(db: Session, state: str) -> None:
    run = _run(db, factories.recording(db), SlotOutcome("events", state, "internal"))
    assert run.model_version_id is not None and run.slot_state == state


def test_a_partial_result_becomes_current(db: Session) -> None:
    rec = factories.recording(db)
    repo.make_current(db, _run(db, rec, DONE).id)
    part = _run(db, rec, SlotOutcome("events", "partial", "busy"))
    repo.make_current(db, part.id)
    assert repo.current_run(db, rec.id, ModelTask.events) is part


@pytest.mark.parametrize(
    ("model", "change", "check"),
    [
        (AnalysisRun, {"slot_state": None, "slot_reason": None}, "slot_has_state"),
        (AnalysisRun, {"slot": None}, "slot_has_state"),
        (AnalysisRun, {"engine_version": None}, "slot_has_engine_version"),
        (ModelVersion, {"licence_use": "Any Use"}, "licence_use_code"),
        (ModelVersion, {"licence_use": ""}, "licence_use_code"),
    ],
)
def test_half_a_report_is_refused(
    db: Session, model: type[Any], change: dict[str, Any], check: str
) -> None:
    _run(db, factories.recording(db), DONE)
    with pytest.raises(IntegrityError, match=f"ck_{model.__tablename__}_{check}"):
        db.execute(update(model).values(**change))


@pytest.mark.parametrize("state", ["skipped", "failed"])
def test_a_slot_that_did_not_run_has_a_reason_and_no_model(db: Session, state: str) -> None:
    rec = factories.recording(db)
    good = _run(db, rec, DONE)
    repo.make_current(db, good.id)
    missing = _run(db, rec, SlotOutcome("events", state, "not_installed"), model=False)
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
        (SlotOutcome("events", "partial", "busy"), False, "model_unless_not_run"),
        (SlotOutcome("events", "skipped", None), True, "slot_reason_when_not_done"),
        (SlotOutcome("events", "done", "busy"), True, "slot_reason_when_not_done"),
        (SlotOutcome("events", "failed", ""), True, "slot_reason_code"),
        (SlotOutcome("events", "unspecified", "busy"), True, "slot_state_known"),
        (SlotOutcome("synthetic", "done", None), True, "slot_known"),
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


def test_scores_kept_by_a_new_run_keep_their_file(
    committed: Callable[[], Session], store: LocalStorage, tmp_path: Path
) -> None:
    """Other thresholds make a new run from the same scores; the next real run removes them."""
    db = committed()
    rec = factories.recording(db)
    first, second, third = (_run(db, rec, DONE).id for _ in range(3))
    stored = _scores(store, rec, tmp_path)
    run_scores.add(db, first, stored)
    repo.make_current(db, first)
    run_scores.move(db, first, second)
    assert repo.make_current(db, second) == []
    db.commit()
    assert run_scores.of_current(db, rec.id, ModelTask.events) == stored
    assert repo.make_current(db, third) == [stored.storage_key]
    with pytest.raises(NoResultFound):  # nothing left to keep: not a silent run without scores
        run_scores.move(db, second, third)


def test_two_runs_with_scores_finishing_together_each_return_one_file(
    committed: Callable[[], Session], store: LocalStorage, tmp_path: Path
) -> None:
    db, other = committed(), committed()
    rec = factories.recording(db)
    runs, files = [], []
    for _ in range(3):
        runs.append(_run(db, rec, DONE).id)
        stored = _scores(store, rec, tmp_path)
        run_scores.add(db, runs[-1], stored)
        files.append(stored.storage_key)
    repo.make_current(db, runs[0])
    db.commit()
    rec_id = rec.id

    def promote() -> list[str]:
        retired = repo.make_current(other, runs[2])
        other.commit()
        return retired

    assert repo.make_current(db, runs[1]) == [files[0]]
    with ThreadPoolExecutor(1) as pool:
        try:
            pending = pool.submit(promote)
            with pytest.raises(TimeoutError):  # it waits for the commit below
                pending.result(timeout=1)
        finally:
            db.commit()
        assert pending.result(timeout=20) == [files[1]]
    check = committed()
    current = repo.current_run(check, rec_id, ModelTask.events)
    kept = run_scores.of_current(check, rec_id, ModelTask.events)
    assert current is not None and current.id == runs[2]
    assert kept is not None and kept.storage_key == files[2]


def test_a_search_leaves_what_another_search_found(db: Session) -> None:
    rec = factories.recording(db)
    mv = repo.model_version_id(db, "finder", "r1", ModelTask.sound_spans, "MIT", "any")

    def search(words: str) -> int:
        run = repo.start_run(
            db,
            recording_id=rec.id,
            job_id=None,
            kind=ModelTask.sound_spans,
            model_version_id=mv,
            params={},
            outcome=SlotOutcome("sound_spans", "done", None),
            engine_version="0.8.0",
            search_key=words,
        )
        span = {"layer": Layer.sound_span, "source": Source.model, "run_id": run.id}
        factories.annotation(db, rec, 1.0, 2.0, label=words, **span)
        repo.make_current(db, run.id)
        return run.id

    search("dog")
    siren, dog = search("siren"), search("dog")
    found = db.execute(
        select(Annotation.run_id, Annotation.label)
        .where(Annotation.recording_id == rec.id)
        .order_by(Annotation.run_id)
    ).all()
    assert [tuple(f) for f in found] == [(siren, "siren"), (dog, "dog")]
    current = repo.current_run(db, rec.id, ModelTask.sound_spans, "siren")
    assert current is not None and current.id == siren
    assert rec_repo.current_analyses(db, [rec.id]) == {rec.id: [ModelTask.sound_spans]}


# 3 windows of 2 labels as FP32 take 48 bytes: 3 x (2 x 4 + 8).
@pytest.mark.parametrize(
    ("wrong", "check"),
    [
        ({"rows": 2}, "size"),
        ({"encoding": "f16le"}, "size"),
        ({"labels": ["Speech"]}, "size"),
        ({"encoding": "f64le"}, "encoding"),
        ({"top_k": 1}, "size"),
        ({"top_k": 2}, "size"),
        ({"top_k": 0, "size_bytes": 24}, "top_k"),
        ({"top_k": 3, "size_bytes": 78}, "top_k"),
        ({"declared": ["shown_names"]}, "declared"),
    ],
)
def test_a_row_that_does_not_fit_its_file_is_refused(
    db: Session, store: LocalStorage, tmp_path: Path, wrong: dict[str, Any], check: str
) -> None:
    rec = factories.recording(db)
    run = _run(db, rec, DONE)
    stored = _scores(store, rec, tmp_path)
    with pytest.raises(IntegrityError, match=f"ck_run_scores_{check}"):
        run_scores.add(db, run.id, replace(stored, **wrong))


@pytest.mark.parametrize(("encoding", "number"), [("f32le", "f"), ("f16le", "e")])
def test_a_table_of_the_highest_scores_fits(
    db: Session, store: LocalStorage, tmp_path: Path, encoding: str, number: str
) -> None:
    """The contract's TOP form: `values` and `label_index` are windows x k."""
    labels = [f"label {n}" for n in range(527)]
    table = pb.ScoreTable(
        labels=labels,
        start_s=[0.0, 1.0, 2.0],
        window_s=1.0,
        values=struct.pack(f"<6{number}", *[0.5] * 6),
        label_index=struct.pack("<6H", 7, 526, 0, 1, 2, 3),
    )
    rec = factories.recording(db)
    stored = write_scores(
        store,
        rec.public_id,
        tmp_path,
        labels=table.labels,
        start_s=table.start_s,
        window_s=table.window_s,
        encoding=encoding,
        values=table.values,
        label_index=table.label_index,
    )
    parts = table.values + table.label_index + struct.pack("<3d", *table.start_s)
    assert (stored.top_k, stored.size_bytes) == (2, len(parts))
    run = _run(db, rec, DONE)
    run_scores.add(db, run.id, stored)
    repo.make_current(db, run.id)
    db.expire_all()
    found = run_scores.of_current(db, rec.id, ModelTask.events)
    assert found == stored
    index = read_scores(store, found).label_index
    assert index is not None and index.tolist() == [[7, 526], [0, 1], [2, 3]]


@pytest.mark.parametrize("declared", [None, score_declaration(event_table(events="WINDOW_RULE"))])
def test_what_the_engine_declares_comes_back(
    db: Session, store: LocalStorage, tmp_path: Path, declared: Any
) -> None:
    """Nothing declared is NULL, not the JSON null that the check refuses. A rule has two numbers for each of
    527 labels, and every one is the same FP64 afterwards."""
    rec = factories.recording(db)
    run = _run(db, rec, DONE)
    run_scores.add(db, run.id, _scores(store, rec, tmp_path, declared=declared))
    repo.make_current(db, run.id)
    db.expire_all()
    found = run_scores.of_current(db, rec.id, ModelTask.events)
    assert found is not None and found.declared == declared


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
    reason = plan_of(db, lambda: repo.last_reason(db, recs[7].id, ModelTask.events))
    assert "ix_analysis_runs_recording_id" in reason


# --- a database with rows in it ------------------------------------------------------------------


@pytest.fixture
def old(database_url: str) -> Iterator[Old]:
    with database_at(database_url, BEFORE) as database:
        yield database


def test_the_upgrade_keeps_old_runs_and_says_nothing_about_them(old: Old) -> None:
    rec = old.recording()
    states = [(s, c) for s in ("running", "succeeded", "failed") for c in (True, False)]
    model = old.one(
        "INSERT INTO model_versions (model_key, revision, task) "
        "VALUES ('m', '1', 'events') RETURNING id"
    )
    for state, current in states:
        old.one(
            "INSERT INTO analysis_runs (recording_id, kind, model_version_id, status, is_current) "
            "VALUES (:rec, 'events', :model, CAST(:state AS run_status), :current) RETURNING id",
            rec=old.recording(),
            model=model,
            state=state,
            current=current,
        )
    run = old.run(rec, "events")
    note = old.note(rec, run, "event", "model", "dog")
    rows = (
        "SELECT to_jsonb(r) - ARRAY['slot', 'slot_state', 'slot_reason', 'engine_version', "
        "'search_key'] FROM analysis_runs r ORDER BY id"
    )
    before = old.all(rows)
    assert [(r["status"], r["is_current"]) for r in before] == [*states, ("succeeded", True)]
    old.upgrade()
    assert old.all(rows) == before
    assert old.all("SELECT id FROM annotations") == [note]
    assert old.all(
        "SELECT DISTINCT num_nonnulls(slot, slot_state, slot_reason, engine_version)::text "
        "|| search_key FROM analysis_runs"
    ) == ["0"]
    assert old.all("SELECT DISTINCT licence_use FROM model_versions") == [None]


def test_scores_stored_before_a_declaration_have_none(old: Old, database_url: str) -> None:
    """Up, down and up again: the table stays, and nobody vouches for its names."""
    run = old.run(old.recording(), "events")
    old.upgrade(HERE)
    old.one(
        "INSERT INTO run_scores (run_id, labels, window_s, rows, encoding, storage_key, sha256, "
        "size_bytes) VALUES (:run, CAST('[\"Dog\"]' AS jsonb), 1, 1, 'f32le', 'k', "
        "repeat('0', 64), 12) RETURNING run_id",
        run=run,
    )
    old.upgrade()
    assert old.all("SELECT run_id FROM run_scores WHERE declared IS NULL") == [run]
    command.downgrade(alembic_config(database_url), HERE)
    assert old.all("SELECT to_jsonb(r) ? 'declared' FROM run_scores r") == [False]
    old.upgrade()
    assert old.all("SELECT run_id FROM run_scores WHERE declared IS NULL") == [run]


def _slot_run(
    old: Old, rec: int, kind: str, slot: str, state: str, model: int | None, key: str = ""
) -> int:
    return old.one(
        "INSERT INTO analysis_runs (recording_id, kind, model_version_id, slot, slot_state, "
        "slot_reason, engine_version, is_current, search_key) "
        "VALUES (:rec, CAST(:kind AS model_task), :model, :slot, :state, "
        "CASE WHEN :state <> 'done' THEN 'busy' END, '1', :state = 'done', :key) RETURNING id",
        rec=rec,
        kind=kind,
        model=model,
        slot=slot,
        state=state,
        key=key,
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
    # Two current runs of one kind: the older index would refuse them.
    _slot_run(old, rec, "sound_spans", "sound_spans", "done", finder, key="siren")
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
    assert len(in_models) == 13 and in_models == in_database
