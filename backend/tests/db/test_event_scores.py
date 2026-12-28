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
from app.core.hashing import sha256_file
from app.db.enums import Layer, ModelTask, RunStatus, Source
from app.db.models import AnalysisRun, Annotation, Recording
from app.db.session import get_db
from app.engine.analysis_result import score_declaration
from app.repositories import analysis as repo
from app.repositories import run_scores
from app.repositories.analysis import SlotOutcome
from app.services import event_scores, recordings
from app.storage.base import remove_files
from app.storage.local import LocalStorage
from app.storage.scores import read_scores, write_scores
from tests.db import factories
from tests.db.understand_job import files, runs
from tests.engine.analysis_samples import event_table

pytestmark = pytest.mark.db

Make = Callable[[], Session]
EVENTS = ModelTask.events
LABELS = ["Dog", "Bell", "Car"]
# At 0.4: Dog in the second window. At 0.3: Dog in the first three, Car in the last.
SCORES = [[0.25, 0.0, 0.0], [0.5, 0.05, 0.0], [0.3, 0.0, 0.0], [0.0, 0.0, 0.35]]
DOG_AT_03 = {"start_s": 0.0, "end_s": 3.0, "label": "Dog", "confidence": 0.5}
CAR_AT_03 = {
    "start_s": 3.0,
    "end_s": 4.0,
    "label": "Car",
    "confidence": pytest.approx(0.35, abs=1e-3),
}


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


def declares(windows: int = len(SCORES), events: str = "WINDOW_RULE", **other: Any) -> Any:
    """What is stored of an engine's declaration for a table of LABELS, with other values for some features."""
    table = event_table(windows, events)
    del table.labels[len(LABELS) :], table.window_rule.on[len(LABELS) :]
    del table.window_rule.off[len(LABELS) :]
    said = score_declaration(table)
    return said | {"rule": said["rule"] | other} if said and other else said


def analysed(
    db: Session,
    store: LocalStorage,
    tmp: Path,
    rec: Recording,
    scores: list[list[float]] | None = SCORES,
    *,
    top_k: int | None = None,
    declared: Any = ...,
    outcome: SlotOutcome | None = SlotOutcome("events", "done", None),
    threshold: float | None = 0.4,
) -> list[str]:
    """What an analysis at `threshold` leaves behind, null: at the engine's own; answers the files it retired."""
    run = repo.start_run(
        db,
        recording_id=rec.id,
        job_id=None,
        kind=EVENTS,
        model_version_id=repo.model_version_id(db, "set-events", "r1", EVENTS, "MIT", "any"),
        params={"event_threshold": threshold, "rules_version": "1", "windows": 4},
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
            declared=declares(len(scores)) if declared is ... else declared,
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
        "rules_version": "openaudio-windows-3",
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


def test_events_at_the_engines_own_thresholds_have_no_number(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    """Until a person keeps some at one of his."""
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec, threshold=None)
    info = api.get(path(rec)).json()
    assert info["threshold"] is None and info["scores_id"] is not None
    assert keep(api, rec, 0.3, info["scores_id"]).json() == {"count": 2}
    assert api.get(path(rec)).json()["threshold"] == 0.3
    assert runs(db, rec, EVENTS)[0].params["event_threshold"] is None


def test_a_sound_the_engine_does_not_report_stays_out(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    """Its limit is above every score there is. One threshold for all does not switch it on, as in the engine."""
    db = committed()
    rec = factories.recording(db)
    said = declares(label_thresholds=True)
    said["run"] |= {"on": [0.4, 0.4, 2.0], "off": [0.4, 0.4, 2.0]}
    analysed(db, store, tmp_path, rec, declared=said, threshold=None)
    assert look(api, rec, 0.3).json()["events"] == [DOG_AT_03]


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


def test_a_preview_follows_the_rule_that_was_declared(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    """At 0.3 with one quiet window allowed inside an event, three as the shortest, and 250 ms off both ends."""
    db = committed()
    rec = factories.recording(db)
    own = declares(5, gap_steps=1, min_steps=3, offset_ms=250)
    rows = [[0.5, 0.0, 0.9], [0.0, 0.0, 0.9], [0.5, 0.0, 0.0], [0.0] * 3, [0.0] * 3]
    analysed(db, store, tmp_path, rec, rows, declared=own)
    assert look(api, rec, 0.3).json()["events"] == [
        {"start_s": 0.0, "end_s": 2.75, "label": "Dog", "confidence": 0.5}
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


@pytest.mark.parametrize("listed", [0.24, 0.48])
def test_a_threshold_at_the_limit_of_the_highest_scores(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path, listed: float
) -> None:
    """Dog and Bell tie, and Bell is not listed: the lowest threshold is one at which neither counts."""
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec, [[listed, listed, 0.9]], top_k=2)
    info = api.get(path(rec)).json()
    lowest = info["lowest_threshold"]
    assert lowest == pytest.approx(listed / 0.8)
    assert [e["label"] for e in look(api, rec, lowest).json()["events"]] == ["Car"]
    below = float(np.nextafter(np.float32(lowest), np.float32(0)))
    for answer in (look(api, rec, below), keep(api, rec, below, info["scores_id"])):
        assert (answer.status_code, answer.json()["code"]) == (400, "threshold_too_low")


@pytest.mark.parametrize(
    ("declared", "why"),
    [
        (declares(events="UNSPECIFIED"), "does not say which sound names may be shown."),
        (declares() | {"shown_names": False}, "does not say which sound names may be shown."),
        (
            declares(events="NOT_REPRODUCIBLE"),
            "the sound events of this model cannot be recomputed from its scores; for another "
            "threshold, analyse the recording again.",
        ),
        (declares(median_steps=3), "cannot repeat (median_steps)."),
    ],
)
def test_a_table_is_used_only_as_far_as_the_engine_declares_it(
    api: TestClient,
    committed: Make,
    store: LocalStorage,
    tmp_path: Path,
    declared: dict[str, Any] | None,
    why: str,
) -> None:
    """Refused on all three routes, without a name from the table in any answer."""
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec, declared=declared)
    [file] = files(store.root)
    scores_id = sha256_file(file)
    info = api.get(path(rec))
    assert info.status_code == 200 and info.json()["scores_id"] is None
    assert info.json()["unavailable"].startswith("The sensitivity cannot be changed: ")
    assert why in info.json()["unavailable"]
    for answer in (look(api, rec, 0.3), keep(api, rec, 0.3, scores_id)):
        assert (answer.status_code, answer.json()["code"]) == (409, "scores_unusable")
        assert why.rstrip(".") in answer.json()["detail"]
        assert not any(label in answer.text for label in LABELS)
    assert events(db, rec) == [(1.0, 2.0, "Dog", Source.model)] and len(runs(db, rec, EVENTS)) == 1


def test_kept_events_are_marked_until_a_new_analysis(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    """Beside the slider and on every event, also when the slider itself is off."""
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)

    def marks() -> tuple[bool, set[bool]]:
        rows = api.get(f"/api/v1/recordings/{rec.public_id}/annotations").json()["items"]
        assert rows and all(r["model_key"] == "set-events" for r in rows)
        return api.get(path(rec)).json()["approximate"], {r["approximate"] for r in rows}

    assert marks() == (False, {False})
    assert keep(api, rec, 0.3, api.get(path(rec)).json()["scores_id"]).status_code == 200
    assert marks() == (True, {True})
    [file] = files(store.root)
    file.unlink()
    assert api.get(path(rec)).json()["unavailable"] is not None and marks() == (True, {True})
    analysed(db, store, tmp_path, rec)
    assert marks() == (False, {False})


def test_the_same_scores_under_another_declaration_are_not_kept(
    api: TestClient,
    committed: Make,
    store: LocalStorage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The names and the declaration are not in the file: its hash is the same."""
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    scores_id = api.get(path(rec)).json()["scores_id"]
    db.rollback()
    real = repo.lock_recording

    def lock(session: Session, recording_id: int) -> None:
        monkeypatch.setattr(event_scores.repo, "lock_recording", real)
        analysed(db, store, tmp_path, rec, declared=None)
        real(session, recording_id)

    monkeypatch.setattr(event_scores.repo, "lock_recording", lock)
    answer = keep(api, rec, 0.3, scores_id)
    assert (answer.status_code, answer.json()["code"]) == (409, "scores_replaced")
    assert len(runs(db, rec, EVENTS)) == 2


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
        ("model without", "its model gives none for each moment"),
        ("part of a model without", "its model gives none for each moment"),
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
    elif state == "model without":
        analysed(db, store, tmp_path, rec, None, threshold=None)
    elif state == "part of a model without":
        late = SlotOutcome("events", "partial", "deadline")
        analysed(db, store, tmp_path, rec, None, outcome=late, threshold=None)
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
        assert [e["label"] for e in answer.json()["events"]] == ["Bell"]
    else:
        assert answer.json()["code"] == "scores_replaced"


def test_a_file_that_is_gone_for_good_is_no_scores(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    """Nothing replaced the run, so there is nothing newer to look at again."""
    db = committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    scores_id = api.get(path(rec)).json()["scores_id"]
    [file] = files(store.root)
    file.unlink()
    info = api.get(path(rec))
    assert info.status_code == 200 and info.json()["scores_id"] is None
    assert "the file with its scores is missing" in info.json()["unavailable"]
    for answer in (look(api, rec, 0.3), keep(api, rec, 0.3, scores_id)):
        assert (answer.status_code, answer.json()["code"]) == (409, "no_scores")
    assert len(runs(db, rec, EVENTS)) == 1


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


def test_two_who_keep_at_once_take_turns(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    """Both wait for the recording with their events worked out. The second replaces the first's, and the
    one table goes along."""
    db, other = committed(), committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    scores_id = api.get(path(rec)).json()["scores_id"]
    before = files(store.root)
    repo.lock_recording(other, rec.id)
    with ThreadPoolExecutor(2) as pool:
        try:
            pending = {t: pool.submit(keep, api, rec, t, scores_id) for t in (0.3, 0.34)}
            for each in pending.values():
                with pytest.raises(TimeoutError):  # it waits for the lock
                    each.result(timeout=1)
        finally:
            other.rollback()
        answers = {t: p.result(timeout=20) for t, p in pending.items()}
    assert {t: (a.status_code, a.json()) for t, a in answers.items()} == {
        0.3: (200, {"count": 2}),
        0.34: (200, {"count": 2}),
    }
    [now] = [r for r in runs(db, rec, EVENTS) if r.is_current]
    start_s = {0.3: 0.0, 0.34: 1.0}[now.params["event_threshold"]]
    assert events(db, rec) == [
        (start_s, 3.0, "Dog", Source.model),
        (3.0, 4.0, "Car", Source.model),
    ]
    assert len(runs(db, rec, EVENTS)) == 3 and files(store.root) == before
    assert api.get(path(rec)).json()["scores_id"] == scores_id


def test_a_recording_deleted_while_its_events_are_kept_is_gone(
    api: TestClient, committed: Make, store: LocalStorage, tmp_path: Path
) -> None:
    db, other = committed(), committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    scores_id, rec_id = api.get(path(rec)).json()["scores_id"], rec.id
    gone = Recording(public_id=rec.public_id)
    other.execute(select(Recording.id).where(Recording.id == rec_id).with_for_update())
    with ThreadPoolExecutor(1) as pool:
        try:
            pending = pool.submit(keep, api, gone, 0.3, scores_id)
            with pytest.raises(TimeoutError):
                pending.result(timeout=1)
            recordings.delete_recording(other, store, gone.public_id)
        finally:
            other.rollback()
        answer = pending.result(timeout=20)
    assert (answer.status_code, answer.json()["code"]) == (404, "not_found")
    left = select(AnalysisRun.id).where(AnalysisRun.recording_id == rec_id)
    assert db.scalars(left).all() == [] and files(store.root) == []


def test_a_delete_waits_for_events_being_kept_and_takes_them_along(
    api: TestClient,
    committed: Make,
    store: LocalStorage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, other = committed(), committed()
    rec = factories.recording(db)
    analysed(db, store, tmp_path, rec)
    scores_id, rec_id, public_id = api.get(path(rec)).json()["scores_id"], rec.id, rec.public_id
    db.rollback()
    real = repo.make_current
    with ThreadPoolExecutor(1) as pool:
        deleting: list[Any] = []

        def make_current(session: Session, run_id: int) -> list[str]:
            deleting.append(pool.submit(recordings.delete_recording, other, store, public_id))
            with pytest.raises(TimeoutError):  # it waits for `keep`
                deleting[0].result(timeout=1)
            return real(session, run_id)

        monkeypatch.setattr(event_scores.repo, "make_current", make_current)
        answer = keep(api, Recording(public_id=public_id), 0.3, scores_id)
        assert (answer.status_code, answer.json()) == (200, {"count": 2})
        deleting[0].result(timeout=20)
    left = select(AnalysisRun.id).where(AnalysisRun.recording_id == rec_id)
    assert db.scalars(left).all() == [] and files(store.root) == []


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
