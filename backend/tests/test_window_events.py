"""Sound events from stored window scores, against tables and answers written by hand, the cases of the
engine's own join tests, and the rule written out slowly."""

from __future__ import annotations

import tracemalloc
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest

from app.analysis import window_events
from app.analysis.window_events import TooManyEvents, find_events, lowest_threshold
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


def found(
    scores: WindowScores, threshold: float, *, window_s: float = 1.0, duration_s: float | None = 60
) -> list[Event]:
    names = [f"label {i}" for i in range(9)]
    events = find_events(scores, names, window_s, threshold, duration_s)
    return [(e.start_s, e.end_s, e.label, round(e.confidence, 4)) for e in events]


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
        # parts_up_to_the_gap_apart_are_one_event, with no gap allowed (the engine's rule here)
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
def test_rethreshold_equals_the_engine(
    hits: list[tuple[int, int, float]], on: float, want: list[tuple[int, int, float]]
) -> None:
    scores = np.zeros((1000, 1), "<f4")
    for start, end, peak in hits:
        scores[start:end] = peak
    events = found(WindowScores(np.arange(1000.0), scores, None), on, duration_s=1000)
    assert [(a, b, p) for a, b, _, p in events] == want


def test_labels_are_joined_apart_and_come_by_start_then_confidence() -> None:
    scores = table([[0.0, 0.5, 0.9], [0.6, 0.5, 0.9], [0.6, 0.0, 0.0]])
    assert found(scores, 0.5) == [
        (0.0, 2.0, "label 2", 0.9),
        (0.0, 2.0, "label 1", 0.5),
        (1.0, 3.0, "label 0", 0.6),
    ]


def test_a_window_without_scores_cuts_a_sound_and_windows_that_overlap_join_it() -> None:
    all_loud = [[0.9]] * 4
    # The window at 2 s failed; the last lies closer, and the recording ends inside it.
    assert times(table(all_loud, [0.0, 1.0, 3.0, 3.4]), 0.5, duration_s=4.1) == [
        (0.0, 2.0),
        (3.0, 4.1),
    ]
    # Windows of 10 s every 5 s: the quiet one between two loud ones leaves no hole.
    overlapping = table([[0.9], [0.0], [0.9], [0.0], [0.0], [0.9]], [0, 5, 10, 15, 20, 25])
    assert times(overlapping, 0.5, window_s=10) == [(0, 20), (25, 35)]


def test_a_recording_of_unknown_length_is_not_clipped() -> None:
    assert times(column([0.9]), 0.5, duration_s=None) == [(0.0, 1.0)]
    assert times(table([[0.9]], [3.0]), 0.5, duration_s=3.0) == []


def slowly(full: np.ndarray, threshold: float) -> set[Event]:
    """The rule, a label and a window at a time."""
    out = set()
    for label in range(full.shape[1]):
        run: list[int] = []
        for window in range(full.shape[0] + 1):
            if window < full.shape[0] and full[window, label] > 0.8 * threshold:
                run.append(window)
                continue
            if run and max(full[run, label]) >= threshold:
                peak = round(float(max(full[run, label])), 4)
                out.add((float(run[0]), run[-1] + 1.0, f"label {label}", peak))
            run = []
    return out


def test_both_forms_equal_the_rule_written_out(monkeypatch: pytest.MonkeyPatch) -> None:
    """The highest 5 of 9 give the same events as all 9, down to the lowest threshold they allow."""
    monkeypatch.setattr(
        window_events, "_LABELS_AT_ONCE", 4
    )  # 9 labels: three pieces, the last of one
    numbers = np.random.default_rng(46).random((200, 9)) ** 8
    full = table(numbers.round(3).tolist())
    few = top(full, 5)
    lowest = lowest_threshold(few)
    compared = 0
    for threshold in (0.153, 0.353, 0.553, 0.753, 0.953):  # no score is within rounding of these
        want = slowly(numbers.round(3), threshold)
        assert set(found(full, threshold, duration_s=200)) == want
        if threshold >= lowest:
            assert set(found(few, threshold, duration_s=200)) == want
            compared += len(want)
    assert compared > 100 and 0.2 < lowest < 0.95


def test_the_highest_scores_answer_down_to_a_threshold_and_not_below() -> None:
    full = table([[0.9, 0.08, 0.05], [0.4, 0.3, 0.24]])
    # The second window lists 0.4 and 0.3, so a third label may have up to 0.3: 0.3 / 0.8.
    assert lowest_threshold(top(full, 2)) == pytest.approx(0.375)
    at = 0.375 + 1e-6
    assert found(top(full, 2), at) == found(full, at)
    assert found(top(full, 2), 0.24) != found(full, 0.24)
    assert lowest_threshold(full) == 0.0
    assert lowest_threshold(top(table([[0.95, 0.9]]), 1)) > 1  # nothing can be said
    nothing = WindowScores(np.empty(0), np.empty((0, 2)), np.empty((0, 2), "<u2"))
    assert lowest_threshold(nothing) == 0.0 and found(nothing, 0.0) == []


def test_no_windows_are_no_events() -> None:
    assert found(WindowScores(np.empty(0), np.empty((0, 3), "<f4"), None), 0.0) == []


def test_more_events_than_can_be_shown_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(window_events, "MAX_EVENTS", 3)
    on_and_off = [0.9, 0.0] * 3
    assert len(found(column(on_and_off), 0.5)) == 3
    with pytest.raises(TooManyEvents):
        found(column([*on_and_off, 0.9]), 0.5)


def test_the_largest_table_is_read_in_pieces(tmp_path: Path) -> None:
    """16 MiB, the most the engine sends: 527 labels as FP32."""
    rows = 16 * 1024 * 1024 // (527 * 4)
    scores = np.zeros((rows, 527), "<f4")
    scores[100:200, 5] = 0.9
    store = LocalStorage(tmp_path / "media")
    names = [f"label {i}" for i in range(527)]
    stored = write_scores(
        store,
        uuid4(),
        tmp_path,
        labels=names,
        start_s=np.arange(float(rows)).tolist(),
        window_s=1.0,
        encoding="f32le",
        values=scores.tobytes(),
    )
    tracemalloc.start()
    try:
        events = find_events(read_scores(store, stored), names, 1.0, 0.3, None)
        _, most = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert [(e.start_s, e.end_s, e.label) for e in events] == [(100.0, 200.0, "label 5")]
    assert most < stored.size_bytes / 4
