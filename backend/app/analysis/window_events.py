"""Sound events from the stored scores of a run's windows, at any threshold (no I/O).

The rule is this module's own, with a window as the smallest step:

* a label is heard in every window that scores above 0.8 of the threshold;
* windows of one label that touch or overlap are one event; a window without scores cuts it;
* the event stays when its highest score reaches the threshold, both rounded to FP16.

An engine may do more: find the edges of a sound inside a window, close gaps, drop short sounds.
`event_rule` lists what this one does, and refuses the table of an engine whose rule is another.

The table is read a piece of windows at a time, so memory does not grow with it. At most 128 bytes (sixteen
numbers of 8) are held for each score of a piece and for each label whose sound goes on in the next one;
beside them, only the events.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final, NamedTuple

import numpy as np

from app.ml.runtime import EventTag
from app.storage.scores import WindowScores

# Of the threshold: what a sound has to stay above once it is heard.
OFF_OF_ON: Final = 0.8
# More than a timeline can show, or a person look through.
MAX_EVENTS: Final = 5_000
# Scores copied from the mapped file at a time; one window at least.
_SCORES_AT_ONCE: Final = 32 * 1024
_TOUCH_S: Final = 1e-6


class TooManyEvents(ValueError):
    """More than `MAX_EVENTS` at this threshold."""


class _Parts(NamedTuple):
    """Stretches of a label in seconds, each with its highest score."""

    label: np.ndarray
    start: np.ndarray
    end: np.ndarray
    peak: np.ndarray

    def take(self, which: np.ndarray) -> _Parts:
        return _Parts(*(column[which] for column in self))


def _off(threshold: float | np.float32) -> np.float32:
    # FP32, or an FP16 0.3 is not 0.3.
    return np.float32(threshold) * np.float32(OFF_OF_ON)


def _least(table: WindowScores) -> np.float32:
    """No label that is missing from a window scored above this."""
    if table.label_index is None or not table.values.size:
        return np.float32(0)
    # The highest comes first in a row, so its lowest is the last.
    return np.float32(table.values[:, -1].max())


def covers(table: WindowScores, threshold: float) -> bool:
    """Whether the table answers this threshold exactly. With only the highest scores of each window, a
    label that is not listed scored at most the lowest that is: that must not be a score that counts."""
    return bool(_off(threshold) >= _least(table))


def lowest_threshold(table: WindowScores) -> float:
    """The lowest threshold the table `covers`; above 1 when there is none."""
    least = _least(table)
    if not least:
        return 0.0
    lowest = least / np.float32(OFF_OF_ON)
    # The quotient may round to either side of it.
    while _off(lowest) >= least:
        lowest = np.nextafter(lowest, np.float32(0))
    while _off(lowest) < least:
        lowest = np.nextafter(lowest, np.float32(np.inf))
    # The shortest number that is this one as FP32: 0.3, not 0.30000001192092896.
    return float(str(lowest))


def find_events(
    table: WindowScores,
    labels: Sequence[str],
    window_s: float,
    threshold: float,
    duration_s: float | None,
) -> list[EventTag]:
    """The events by start, the surest first; clipped to the recording's length when it is known."""
    lasts = np.inf if duration_s is None else duration_s
    rows, width = table.values.shape
    at_once = max(1, _SCORES_AT_ONCE // max(1, width))
    events: list[EventTag] = []
    going_on: _Parts | None = None
    for at in range(0, rows, at_once):
        until = at + at_once
        parts = _joined(_heard(table, at, until, _off(threshold), window_s, lasts, going_on))
        going_on = None
        if until < rows:
            open_ = parts.end + _TOUCH_S >= table.starts[until]
            going_on, parts = parts.take(open_), parts.take(~open_)
        stays = parts.peak.astype(np.float16) >= np.float16(threshold)
        parts = parts.take(stays & (parts.end > parts.start))
        if len(events) + parts.label.size > MAX_EVENTS:
            raise TooManyEvents
        events += [
            EventTag(float(start), float(end), labels[label], float(peak))
            for label, start, end, peak in zip(*parts, strict=True)
        ]
    return sorted(events, key=lambda e: (e.start_s, -e.confidence, e.label))


def _heard(
    table: WindowScores,
    at: int,
    until: int,
    off: np.float32,
    window_s: float,
    lasts: float,
    going_on: _Parts | None,
) -> _Parts:
    """The windows from `at` to `until` in which a label is heard, after the sounds that go on from the
    piece before."""
    scores = np.array(table.values[at:until], np.float32)
    window, label = np.nonzero(scores > off)
    peak = scores[window, label]
    if table.label_index is not None:
        label = table.label_index[at:until][window, label].astype(np.int64)
    start = table.starts[at:until][window]
    end = np.minimum(start + window_s, lasts)
    heard = _Parts(label, start, end, peak)
    if going_on is None or not going_on.label.size:
        return heard
    return _Parts(*(np.concatenate(both) for both in zip(going_on, heard, strict=True)))


def _joined(parts: _Parts) -> _Parts:
    """The parts of a label that touch or overlap as one, by label, then start. In: by start."""
    if not parts.label.size:
        return parts
    parts = parts.take(np.argsort(parts.label, kind="stable"))
    label, start, end, peak = parts
    cut = (label[1:] != label[:-1]) | (start[1:] > end[:-1] + _TOUCH_S)
    first = np.flatnonzero(np.concatenate(([True], cut)))
    last = np.append(first[1:], label.size) - 1
    return _Parts(label[first], start[first], end[last], np.maximum.reduceat(peak, first))
