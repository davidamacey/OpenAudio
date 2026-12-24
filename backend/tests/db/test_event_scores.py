"""The sensitivity of the sound events, through its routes: a run with stored scores, a preview, and the
events a person keeps."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.app import create_app
from app.api.deps import get_storage
from app.core.config import get_settings
from app.db.enums import Layer, ModelTask, RunStatus, Source
from app.db.models import AnalysisRun, Annotation, Recording
from app.db.session import get_db
from app.repositories import analysis as repo
from app.repositories import run_scores
from app.repositories.analysis import SlotOutcome
from app.services import event_scores
from app.storage.base import remove_files
from app.storage.local import LocalStorage
from app.storage.scores import read_scores, write_scores
from tests.db import factories
from tests.db.understand_job import files, runs

pytestmark = pytest.mark.db

Make = Callable[[], Session]
EVENTS = ModelTask.events
LABELS = ["Dog", "Speech", "Car"]
# At 0.4: Dog in the second window. At 0.3: Dog in the first three, Car in the last.
SCORES = [[0.25, 0.0, 0.0], [0.5, 0.05, 0.0], [0.3, 0.0, 0.0], [0.0, 0.0, 0.35]]
DOG_AT_03 = {"start_s": 0.0, "end_s": 3.0, "label": "Dog", "confidence": 0.5}
CAR_AT_03 = {"start_s": 3.0, "end_s": 4.0, "label": "Car", "confidence": pytest.approx(0.35)}


@pytest.fixture
def store(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path / "media")


@pytest.fixture
def api(committed: Make, store: LocalStorage) -> Iterator[TestClient]:
    app = create_app(get_settings())

    def session() -> Iterator[Session]:
        db = committed()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = session
    app.dependency_overrides[get_storage] = lambda: store
    # A failure that is not one of the API's own errors is raised here, never read as a status.
    yield TestClient(app)


def analysed(
    db: Session,
    store: LocalStorage,
    tmp: Path,
    rec: Recording,
    scores: list[list[float]] | None = SCORES,
    *,
    top_k: int | None = None,
    outcome: SlotOutcome | None = SlotOutcome("events", "done", None),
) -> list[str]:
    """What an analysis at 0.4 leaves behind; answers the files it retired."""
    run = repo.start_run(
        db,
        recording_id=rec.id,
        job_id=None,
        kind=EVENTS,
        model_version_id=repo.model_version_id(db, "set-events", "r1", EVENTS, "MIT", "any"),
        params={"event_threshold": 0.4, "rules_version": "1", "windows": 4},
        outcome=outcome,
        engine_version="9.9.9" if outcome else None,
    )
    factories.annotation(
        db, rec, 1.0, 2.0, layer=Layer.event, source=Source.model, label="Dog", run_id=run.id
    )
    if scores is not None:
        values, index = np.array(scores, "<f4"), b""
        if top_k is not None:
            order = np.argsort(-values, axis=1, kind="stable")[:, :top_k]
            values, index = np.take_along_axis(values, order, axis=1), order.astype("<u2").tobytes()
        stored = write_scores(
            store,
            rec.public_id,
            tmp,
            labels=LABELS,
            start_s=[float(i) for i in range(len(scores))],
            window_s=1.0,
            encoding="f32le",
            values=values.tobytes(),
            label_index=index,
        )
        run_scores.add(db, run.id, stored)
    retired = repo.make_current(db, run.id)
    db.commit()
    return retired


def path(rec: Recording, rest: str = "") -> str:
    return f"/api/v1/recordings/{rec.public_id}/event-scores{rest}"


def look(api: TestClient, rec: Recording, threshold: float) -> Any:
    return api.get(path(rec, "/events"), params={"threshold": threshold})


def keep(api: TestClient, rec: Recording, threshold: float, scores_id: str) -> Any:
    return api.post(path(rec, "/keep"), json={"threshold": threshold, "scores_id": scores_id})


def events(db: Session, rec: Recording) -> list[tuple[float, float, str | None, Source]]:
    db.expire_all()
    rows = db.execute(
        select(Annotation.start_s, Annotation.end_s, Annotation.label, Annotation.source)
        .where(Annotation.recording_id == rec.id, Annotation.layer == Layer.event)
        .order_by(Annotation.start_s, Annotation.label)
    )
    return [tuple(r) for r in rows]


def test_a_preview_shows_other_events_and_changes_nothing(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    info = api.get(path(rec)).json()
    assert (info["threshold"], info["lowest_threshold"], info["top_k"]) == (0.4, 0.0, None)
    assert info["unavailable"] is None and info["incomplete"] is None
    body = look(api, rec, 0.3).json()
    assert body["events"] == [DOG_AT_03, CAR_AT_03]
    assert body["threshold"] == 0.3 and body["scores_id"] == info["scores_id"]
    assert [e["label"] for e in look(api, rec, 0.4).json()["events"]] == ["Dog"]
    assert events(db, rec) == [(1.0, 2.0, "Dog", Source.model)]
    assert len(runs(db, rec, EVENTS)) == 1


def test_kept_events_are_the_ones_shown_and_the_scores_stay(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    before = files(store.root)
    scores_id = api.get(path(rec)).json()["scores_id"]
    assert keep(api, rec, 0.3, scores_id).json() == {"count": 2}
    assert events(db, rec) == [(0.0, 3.0, "Dog", Source.model), (3.0, 4.0, "Car", Source.model)]
    old, new = runs(db, rec, EVENTS)
    assert (old.is_current, new.is_current, new.status) == (False, True, RunStatus.succeeded)
    assert new.params == {
        "event_threshold": 0.3,
        "rules_version": "openaudio-windows-1",
        "rethreshold": True,
        "windows": 4,
    }
    assert (new.model_version_id, new.engine_version) == (old.model_version_id, "9.9.9")
    assert (new.slot, new.slot_state, new.slot_reason) == ("events", "done", None)
    # The file is still there, so the slider works a second time.
    assert files(store.root) == before
    info = api.get(path(rec)).json()
    assert (info["scores_id"], info["threshold"]) == (scores_id, 0.3)
    assert keep(api, rec, 0.4, scores_id).json() == {"count": 1}
    assert events(db, rec) == [(1.0, 2.0, "Dog", Source.model)]


def test_edited_events_stay(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    run_id = runs(db, rec, EVENTS)[0].id
    of_run: dict[str, Any] = {"layer": Layer.event, "run_id": run_id}
    factories.annotation(db, rec, 5.0, 6.0, label="Wolf", source=Source.model_edited, **of_run)
    factories.annotation(db, rec, 7.0, 8.0, label="Own", source=Source.human, layer=Layer.event)
    db.commit()
    scores_id = api.get(path(rec)).json()["scores_id"]
    assert keep(api, rec, 0.4, scores_id).status_code == 200
    assert [(e[2], e[3]) for e in events(db, rec)] == [
        ("Dog", Source.model),
        ("Wolf", Source.model_edited),
        ("Own", Source.human),
    ]


def test_the_highest_scores_answer_until_their_limit(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec, [[0.5, 0.2, 0.1], [0.4, 0.16, 0.1]], top_k=2)
    info = api.get(path(rec)).json()
    # The first window lists down to 0.2, and 0.2 is what a threshold of 0.25 asks for.
    assert info["lowest_threshold"] == pytest.approx(0.25) and info["top_k"] == 2
    assert look(api, rec, 0.26).json()["events"][0]["end_s"] == 2.0
    for answer in (look(api, rec, 0.24), keep(api, rec, 0.24, info["scores_id"])):
        assert (answer.status_code, answer.json()["code"]) == (400, "threshold_too_low")
        assert "2 highest" in answer.json()["detail"]
    assert len(runs(db, rec, EVENTS)) == 1
    other = factories.recording(db)
    analysed(db, store, tmp_path, other, [[0.95, 0.9, 0.85]], top_k=1)
    assert "Too few scores" in api.get(path(other)).json()["unavailable"]


def test_a_part_of_the_recording_stays_a_part(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    """Its events must not count as a whole result, which only a whole one may replace."""
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec, outcome=SlotOutcome("events", "partial", "deadline"))
    info = api.get(path(rec)).json()
    assert info["incomplete"] == "it did not finish in time"
    assert keep(api, rec, 0.3, info["scores_id"]).status_code == 200
    db.expire_all()
    new = runs(db, rec, EVENTS)[-1]
    assert (new.slot_state, new.slot_reason, new.is_current) == ("partial", "deadline", True)
    assert not repo.has_complete_run(db, rec.id, EVENTS)


@pytest.mark.parametrize(
    ("state", "why"),
    [
        ("never", None),
        ("python", None),
        ("skipped", "no sound events: its model is not installed on the engine"),
        ("no table", "no scores to work with: the recording is too long to keep the score"),
    ],
)
def test_without_scores_the_control_says_why(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path, state: str, why: str
) -> None:
    db = committed()
    rec = factories.recording(db)
    if state == "python":
        analysed(db, store, tmp_path, rec, None, outcome=None)
    elif state == "no table":
        too_large = SlotOutcome("events", "partial", "result_too_large")
        analysed(db, store, tmp_path, rec, None, outcome=too_large)
    elif state == "skipped":
        run = repo.start_run(
            db,
            recording_id=rec.id,
            job_id=None,
            kind=EVENTS,
            model_version_id=None,
            params={},
            outcome=SlotOutcome("events", "skipped", "not_installed"),
            engine_version="9.9.9",
        )
        repo.fail_run(db, run.id)
    db.commit()
    info = api.get(path(rec))
    assert info.status_code == 200 and info.json()["scores_id"] is None
    assert info.json()["unavailable"] is None if why is None else why in info.json()["unavailable"]
    for answer in (look(api, rec, 0.3), keep(api, rec, 0.3, "0" * 64)):
        assert (answer.status_code, answer.json()["code"]) == (409, "no_scores")


def test_what_is_asked_is_checked(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    for wrong in ("-0.1", "1.1", "nan", "inf", "loud"):
        answer = api.get(path(rec, "/events"), params={"threshold": wrong})
        assert (answer.status_code, answer.json()["code"]) == (422, "validation_error"), wrong
    assert api.get(path(rec, "/events")).status_code == 422
    gone = Recording(public_id="00000000-0000-0000-0000-000000000000")
    for answer in (api.get(path(gone)), look(api, gone, 0.3), keep(api, gone, 0.3, "0" * 64)):
        assert (answer.status_code, answer.json()["code"]) == (404, "not_found")


def test_too_many_events_are_an_answer_not_a_flood(
    api: TestClient,
    committed: Make,
    store: LocalStorage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    monkeypatch.setattr("app.analysis.window_events.MAX_EVENTS", 1)
    answer = look(api, rec, 0.3)
    assert (answer.status_code, answer.json()["code"]) == (400, "too_many_events")


# --- a new analysis meanwhile ---------------------------------------------------------------------


def replaced_while_reading(
    monkeypatch: pytest.MonkeyPatch, times: int, replace: Callable[[], None]
) -> None:
    """Another job retires the run between the row and the file, `times` times."""
    left = [times]

    def read(store: LocalStorage, stored: Any) -> Any:
        if left[0]:
            left[0] -= 1
            replace()
        return read_scores(store, stored)

    monkeypatch.setattr(event_scores, "read_scores", read)


@pytest.mark.parametrize(("times", "status"), [(1, 200), (2, 409)])
def test_a_file_that_goes_before_it_is_read_is_looked_for_once_more(
    api: TestClient,
    committed: Make,
    store: LocalStorage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    times: int,
    status: int,
) -> None:
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)

    def replace() -> None:
        louder = [[0.0, 0.9, 0.0]]
        remove_files(store, analysed(db, store, tmp_path, rec, louder))

    replaced_while_reading(monkeypatch, times, replace)
    answer = look(api, rec, 0.3)
    assert answer.status_code == status
    if status == 200:
        assert [e["label"] for e in answer.json()["events"]] == ["Speech"]
    else:
        assert answer.json()["code"] == "scores_replaced"


def test_events_of_replaced_scores_are_not_kept(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    """The person looked at the events of other scores than the recording has now."""
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    seen = look(api, rec, 0.3).json()["scores_id"]
    remove_files(store, analysed(db, store, tmp_path, rec, [[0.0, 0.9, 0.0]]))
    answer = keep(api, rec, 0.3, seen)
    assert (answer.status_code, answer.json()["code"]) == (409, "scores_replaced")
    assert events(db, rec) == [(1.0, 2.0, "Dog", Source.model)]
    assert len(runs(db, rec, EVENTS)) == 2


def test_an_analysis_that_ends_while_events_are_kept_wins(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    """`keep` waits for the recording and then finds other scores. It has worked its events out by then."""
    db, other = committed(), committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    scores_id = api.get(path(rec)).json()["scores_id"]
    rec_id = rec.id
    repo.lock_recording(other, rec_id)
    with ThreadPoolExecutor(1) as pool:
        try:
            pending = pool.submit(keep, api, rec, 0.3, scores_id)
            with pytest.raises(TimeoutError):  # it waits for the lock
                pending.result(timeout=1)
            held = other.get_one(Recording, rec_id)
            retired = analysed(other, store, tmp_path, held, [[0.0, 0.9, 0.0]])
        finally:
            other.rollback()
        answer = pending.result(timeout=20)
    remove_files(store, retired)
    assert (answer.status_code, answer.json()["code"]) == (409, "scores_replaced")
    assert events(db, rec) == [(1.0, 2.0, "Dog", Source.model)]
    assert sum(r.is_current for r in runs(db, rec, EVENTS)) == 1 and len(files(store.root)) == 1


def test_no_connection_waits_for_the_file(
    api: TestClient,
    committed: Make,
    store: LocalStorage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    seen: list[bool] = []
    real = run_scores.current

    def current(session: Session, *args: Any) -> Any:
        sessions.append(session)
        return real(session, *args)

    def read(store: LocalStorage, stored: Any) -> Any:
        seen.append(sessions[-1].in_transaction())
        return read_scores(store, stored)

    sessions: list[Session] = []
    monkeypatch.setattr(event_scores.run_scores, "current", current)
    monkeypatch.setattr(event_scores, "read_scores", read)
    assert look(api, rec, 0.3).status_code == 200
    assert seen == [False]


def test_why_the_newest_run_has_no_result(committed: Make) -> None:
    db = committed()
    rec = factories.recording(db)
    assert repo.last_reason(db, rec.id, EVENTS) is None
    for reason in ("busy", "deadline"):
        db.add(
            AnalysisRun(
                recording_id=rec.id,
                kind=EVENTS,
                status=RunStatus.failed,
                slot="events",
                slot_state="failed",
                slot_reason=reason,
                engine_version="1",
            )
        )
        db.flush()
    assert repo.last_reason(db, rec.id, EVENTS) == "deadline"
