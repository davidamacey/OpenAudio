"""Sound events from the stored scores of a run's windows, at any threshold (no I/O).

The rule is the engine's own (`HitRules` and `join` in its source), with a window as the smallest step:

* a label is heard in every window that scores above 0.8 of the threshold;
* windows of one label that touch or overlap are one event; a window without scores cuts it;
* the event stays when its highest score reaches the threshold, both rounded to FP16.

It is not a copy of an analysis at that threshold. The engine may find the edges of a sound inside a
window, drop short ones and give labels its own names, and the stored table has none of that.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Final

import numpy as np

from app.ml.runtime import EventTag
from app.storage.scores import WindowScores

# Of the threshold: what a sound has to stay above once it is heard.
OFF_OF_ON: Final = 0.8
# More than a timeline can show, or a person look through.
MAX_EVENTS: Final = 5_000
# Labels copied from the mapped file at a time.
_LABELS_AT_ONCE: Final = 32
_TOUCH_S: Final = 1e-6

# Label, window and score of every score that counts, by label, then window.
_Hits = tuple[np.ndarray, np.ndarray, np.ndarray]


class TooManyEvents(ValueError):
    """More than `MAX_EVENTS` at this threshold."""


def lowest_threshold(table: WindowScores) -> float:
    """The lowest threshold the table answers exactly; above 1 when there is none. With only the highest
    scores of each window, a label that is not listed scored at most the lowest that is."""
    if table.label_index is None or not table.values.size:
        return 0.0
    # The highest comes first in a row, so its lowest is the last.
    return float(table.values[:, -1].max()) / OFF_OF_ON


def find_events(
    table: WindowScores,
    labels: Sequence[str],
    window_s: float,
    threshold: float,
    duration_s: float | None,
) -> list[EventTag]:
    """The events by start, the surest first; clipped to the recording's length when it is known."""
    lasts = np.inf if duration_s is None else duration_s
    # FP32, or an FP16 0.3 is not 0.3.
    off = np.float32(threshold) * np.float32(OFF_OF_ON)
    events: list[EventTag] = []
    for label, window, score in _hits(table, off):
        if not label.size:
            continue
        start = table.starts[window]
        end = np.minimum(start + window_s, lasts)
        cut = (label[1:] != label[:-1]) | (start[1:] > end[:-1] + _TOUCH_S)
        first = np.flatnonzero(np.concatenate(([True], cut)))
        last = np.append(first[1:], label.size) - 1
        peak = np.maximum.reduceat(score, first)
        stays = (peak.astype(np.float16) >= np.float16(threshold)) & (end[last] > start[first])
        if len(events) + np.count_nonzero(stays) > MAX_EVENTS:
            raise TooManyEvents
        events += [
            EventTag(float(start[a]), float(end[b]), labels[label[a]], float(p))
            for a, b, p in zip(first[stays], last[stays], peak[stays], strict=True)
        ]
    return sorted(events, key=lambda e: (e.start_s, -e.confidence, e.label))


def _hits(table: WindowScores, off: np.float32) -> Iterator[_Hits]:
    values, label_index = table.values, table.label_index
    if label_index is not None:
        scores = np.asarray(values, np.float32)
        window, place = np.nonzero(scores > off)
        label = np.asarray(label_index[window, place])
        order = np.lexsort((window, label))
        yield label[order], window[order], scores[window, place][order]
        return
    for at in range(0, values.shape[1], _LABELS_AT_ONCE):
        scores = np.array(values[:, at : at + _LABELS_AT_ONCE], np.float32).T
        label, window = np.nonzero(scores > off)
        yield label + at, window, scores[label, window]
