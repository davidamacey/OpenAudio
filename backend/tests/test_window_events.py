"""Sound events from stored window scores, against tables and answers written by hand, cases copied from
the engine's join tests, and the rule written out slowly. The engine's own answers: `test_event_rule.py`."""

from __future__ import annotations

import tracemalloc
from collections.abc import Callable
from pathlib import Path
from typing import Final
from uuid import uuid4

import numpy as np
import pytest

from app.analysis import window_events
from app.analysis.window_events import (
    MAX_EVENTS,
    Limits,
    TooManyEvents,
    WindowRule,
    covers,
    find_events,
    lowest_threshold,
)
from app.storage.local import LocalStorage
from app.storage.scores import WindowScores, read_scores, write_scores

Event = tuple[float, float, str, float]


def table(rows: list[list[float]], starts: list[float] | None = None, dtype: str = "<f4"):
    at = starts if starts is not None else [float(i) for i in range(len(rows))]
    return WindowScores(np.array(at), np.array(rows, dtype), None)


def top(full: WindowScores, k: int) -> WindowScores:
    """The `k` highest of each window, the highest first: the contract's TOP form."""
    order = np.argsort(-full.values, axis=1, kind="stable")[:, :k]
    values = np.take_along_axis(full.values, order, axis=1)
    return WindowScores(full.starts, values, order.astype("<u2"))


def rule(audio_s: float = 60, labels: int = 9, **other: float) -> WindowRule:
    numbers: dict = {"min_steps": 1, "gap_steps": 0, "offset_ms": 0, "step_s": 1.0} | other
    own = Limits(np.full(labels, 0.5, "<f4"), np.full(labels, 0.4, "<f4"))
    return WindowRule(own=own, off_of_on=0.8, audio_s=audio_s, **numbers)


NAMES: Final = [f"label {i}" for i in range(9)]


def found(
    scores: WindowScores, threshold: float, audio_s: float = 60, **numbers: float
) -> list[Event]:
    labels = 9 if scores.label_index is not None else scores.values.shape[1]
    by = rule(audio_s, labels, **numbers)
    events = find_events(scores, NAMES, by, by.at(threshold))
    return [(e.start_s, e.end_s, e.label, round(e.confidence, 4)) for e in events]


def answers(scores: WindowScores, threshold: float, labels: int) -> bool:
    return covers(scores, rule(labels=labels).at(threshold))


def lowest_of(scores: WindowScores, labels: int) -> float:
    return lowest_threshold(scores, rule(labels=labels))


def column(scores: list[float]) -> WindowScores:
    return table([[s] for s in scores])


def times(scores: WindowScores, threshold: float, **kw: float) -> list[tuple[float, float]]:
    return [(start, end) for start, end, *_ in found(scores, threshold, **kw)]


def test_a_sound_lasts_while_it_stays_above_four_fifths_of_the_threshold() -> None:
    dog = column([0.25, 0.5, 0.3, 0.1, 0.45, 0.0])
    # 0.8 x 0.4 = 0.32: the neighbours of 0.5 are too low.
    assert found(dog, 0.4) == [(1.0, 2.0, "label 0", 0.5), (4.0, 5.0, "label 0", 0.45)]
    # 0.8 x 0.3 = 0.24: they belong to it; the 0.1 cuts.
    assert found(dog, 0.3) == [(0.0, 3.0, "label 0", 0.5), (4.0, 5.0, "label 0", 0.45)]


def test_a_sound_that_never_reaches_the_threshold_is_none() -> None:
    assert found(column([0.25, 0.28, 0.29]), 0.3) == []


def test_the_scores_at_the_edge_count_in_both_encodings() -> None:
    """As FP16 0.3 is above 0.3 and 0.1 is below 0.1; the engine rounds both sides."""
    for dtype in ("<f2", "<f4"):
        for score in (0.1, 0.3, 0.6, 0.69):
            assert times(table([[score]], dtype=dtype), score) == [(0.0, 1.0)], (dtype, score)
            assert times(table([[score]], dtype=dtype), score + 0.01) == []


# engine/crates/ot-encoder/src/events/tests.rs in the engine's repository; a step there is a window here.
@pytest.mark.parametrize(
    ("hits", "on", "want"),
    [
        # a_run_cut_at_window_borders_is_one_event
        (
            [(500, 610, 0.5), (750, 1000, 0.5), (240, 250, 0.625), (250, 500, 0.875)],
            0.5,
            [(240, 610, 0.875), (750, 1000, 0.5)],
        ),
        # parts_up_to_the_gap_apart_are_one_event, with no gap allowed
        (
            [(0, 5, 0.75), (8, 10, 0.5), (14, 20, 0.5)],
            0.5,
            [(0, 5, 0.75), (8, 10, 0.5), (14, 20, 0.5)],
        ),
        # a_peak_at_the_threshold_counts
        ([(0, 4, 0.69)], 0.69, [(0, 4, 0.69)]),
        ([(0, 4, 0.6875)], 0.69, []),
        ([(0, 4, 0.625), (4, 8, 0.75), (8, 9, 0.625)], 0.75, [(0, 9, 0.75)]),
    ],
)
def test_the_cases_of_the_engines_join_with_a_window_as_a_step(
    hits: list[tuple[int, int, float]], on: float, want: list[tuple[int, int, float]]
) -> None:
    scores = np.zeros((1000, 1), "<f4")
    for start, end, peak in hits:
        scores[start:end] = peak
    events = found(WindowScores(np.arange(1000.0), scores, None), on, audio_s=1000)
    assert [(a, b, p) for a, b, _, p in events] == [
        (start, end, round(float(np.float16(peak)), 4)) for start, end, peak in want
    ]


def test_labels_are_joined_apart_and_come_by_start_then_place() -> None:
    scores = table([[0.0, 0.5, 0.9], [0.6, 0.5, 0.9], [0.6, 0.0, 0.0]])
    assert found(scores, 0.5) == [
        (0.0, 2.0, "label 1", 0.5),
        (0.0, 2.0, "label 2", 0.8999),
        (1.0, 3.0, "label 0", 0.6001),
    ]


def test_a_window_without_scores_is_a_step_that_heard_nothing() -> None:
    """The window at 2 s failed. Times are counted in steps, whatever the starts were rounded to."""
    scores = table([[0.9]] * 4, [0.0, 1.0, 3.0001, 4.0])
    assert times(scores, 0.5, audio_s=4.5) == [(0.0, 2.0), (3.0, 4.5)]
    assert times(scores, 0.5, audio_s=4.5, gap_steps=1) == [(0.0, 4.5)]


def test_an_event_past_the_end_of_the_audio_is_none() -> None:
    assert times(table([[0.9]], [3.0]), 0.5, audio_s=3.0) == []
    assert times(column([0.9, 0.0, 0.9]), 0.5, offset_ms=-500, audio_s=2.5) == [(0.5, 1.5)]


def slowly(full: np.ndarray, threshold: float, gap: int, shortest: int) -> list[Event]:
    """The rule, a label and a window at a time."""
    out = []
    for label in range(full.shape[1]):
        runs: list[list[int]] = []
        for window in np.flatnonzero(full[:, label] > 0.8 * threshold).tolist():
            if runs and window - runs[-1][-1] - 1 <= gap:
                runs[-1].append(window)
            else:
                runs.append([window])
        for run in runs:
            peak = float(np.float16(max(full[run, label])))
            if peak >= threshold and run[-1] - run[0] + 1 >= shortest:
                out.append((run[0], label, run[-1] + 1.0, round(peak, 4)))
    return [(float(start), end, NAMES[label], peak) for start, label, end, peak in sorted(out)]


@pytest.mark.parametrize("at_once", [1, 27, 32 * 1024])  # a window, three, all of them
@pytest.mark.parametrize(("gap", "shortest"), [(0, 1), (2, 1), (4, 3)])
def test_both_forms_equal_the_rule_written_out(
    monkeypatch: pytest.MonkeyPatch, at_once: int, gap: int, shortest: int
) -> None:
    """The highest 5 of 9 give the same events as all 9, down to the lowest threshold they allow, and a
    sound that goes on over the pieces the table is read in stays one, also when its gap is at their border."""
    monkeypatch.setattr(window_events, "_SCORES_AT_ONCE", at_once)
    numbers = np.random.default_rng(46).random((200, 9)) ** 8
    full = table(numbers.round(3).tolist())
    few = top(full, 5)
    lowest = lowest_of(few, 9)
    by = {"audio_s": 200, "gap_steps": gap, "min_steps": shortest}
    compared = 0
    for threshold in (
        0.1535,
        0.3535,
        0.5535,
        0.7535,
        0.9535,
    ):  # no score is within rounding of these
        want = slowly(numbers.round(3), threshold, gap, shortest)
        assert found(full, threshold, **by) == want
        if threshold >= lowest:
            assert found(few, threshold, **by) == want
            compared += len(want)
    assert compared > 20 and 0.2 < lowest < 0.95


def test_the_highest_scores_answer_down_to_a_threshold_and_not_below() -> None:
    full = table([[0.9, 0.08, 0.05], [0.4, 0.3, 0.24]])
    # The second window lists 0.4 and 0.3, so a third label may have up to 0.3: 0.3 / 0.8.
    assert lowest_of(top(full, 2), 3) == pytest.approx(0.375)
    at = 0.375 + 1e-6
    assert found(top(full, 2), at) == found(full, at)
    assert found(top(full, 2), 0.24) != found(full, 0.24)
    assert lowest_of(full, 3) == 0.0
    assert lowest_of(top(table([[0.95, 0.9]]), 1), 2) > 1  # nothing can be said
    nothing = WindowScores(np.empty(0), np.empty((0, 2)), np.empty((0, 2), "<u2"))
    assert lowest_of(nothing, 3) == 0.0 and found(nothing, 0.0) == []


def test_the_highest_scores_of_every_label_have_no_limit() -> None:
    every = top(table([[0.9, 0.3]]), 2)
    assert lowest_of(every, 2) == 0.0 and answers(every, 0.0, 2)
    assert not answers(every, 0.3, 3)


def test_a_tie_at_the_limit_of_the_highest_scores_is_refused() -> None:
    """The lowest listed score of a window over 0.8 can round to a threshold of which 0.8 is below that
    score again. A label that is not listed and scored the same would then count in the whole table only."""
    rounded = 0
    for score in (np.arange(1, 800) / 1000).astype("<f4"):
        full = table([[0.9, float(score), float(score)]])
        few, naive = top(full, 2), float(score) / 0.8
        rounded += not answers(few, naive, 3)
        for threshold in (naive, lowest_of(few, 3)):
            if answers(few, threshold, 3):
                assert found(few, threshold) == found(full, threshold), (score, threshold)
        lowest = np.float32(lowest_of(few, 3))
        assert answers(few, float(lowest), 3)
        assert not answers(few, float(np.nextafter(lowest, np.float32(0))), 3)
    assert rounded > 10, "no score of this test is at a rounding edge"


def test_no_windows_are_no_events() -> None:
    assert found(WindowScores(np.empty(0), np.empty((0, 3), "<f4"), None), 0.0) == []


def test_more_events_than_can_be_shown_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(window_events, "MAX_EVENTS", 3)
    on_and_off = [0.9, 0.0] * 3
    assert len(found(column(on_and_off), 0.5)) == 3
    with pytest.raises(TooManyEvents):
        found(column([*on_and_off, 0.9]), 0.5)


MIB: Final = 1024 * 1024


def largest(store: LocalStorage, tmp: Path, top_k: int | None, loud: Callable[[int], np.ndarray]):
    """16 MiB, the most the engine sends, with every score above the threshold where `loud` says so."""
    width = top_k or 527
    rows = 16 * MIB // (width * (4 if top_k is None else 6))
    scores = np.where(loud(rows)[:, None], 0.9, 0.0).astype("<f4").repeat(width, axis=1)
    index = np.tile(np.arange(width, dtype="<u2"), (rows, 1)).tobytes() if top_k else b""
    return write_scores(
        store,
        uuid4(),
        tmp,
        labels=[f"label {i}" for i in range(527)],
        start_s=np.arange(float(rows)).tolist(),
        window_s=1.0,
        encoding="f32le",
        values=scores.tobytes(),
        label_index=index,
    )


@pytest.mark.parametrize("top_k", [None, 20])
@pytest.mark.parametrize("loud", ["always", "every other window"])
def test_memory_does_not_grow_with_a_table_full_of_scores(
    tmp_path: Path, top_k: int | None, loud: str
) -> None:
    """The bound is the one `window_events` states: 128 bytes for each score of a piece and for each
    label's open sound, the starts, and the events (three numbers of 24 bytes, the object, its place in
    the list)."""
    store = LocalStorage(tmp_path / "media")
    every = 1 if loud == "always" else 2
    stored = largest(store, tmp_path, top_k, lambda rows: np.arange(rows) % every == 0)
    bound = 128 * (window_events._SCORES_AT_ONCE + 527) + 8 * stored.rows + 256 * MAX_EVENTS
    assert bound < 7 * MIB < stored.size_bytes / 2
    table, by = read_scores(store, stored), rule(float(stored.rows), 527)
    tracemalloc.start()
    try:
        if loud == "always":
            events = find_events(table, stored.labels, by, by.at(0.01))
            assert len(events) == (top_k or 527)
            assert {(e.start_s, e.end_s) for e in events} == {(0.0, float(stored.rows))}
        else:
            with pytest.raises(TooManyEvents):
                find_events(table, stored.labels, by, by.at(0.01))
        _, most = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert most < bound, f"{most / MIB:.1f} MiB"
