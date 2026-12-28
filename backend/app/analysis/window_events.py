"""Sound events from the stored scores of a run's windows, at any threshold (no I/O).

This is the engine's `WindowRule` (engine-contract/engine.proto has the words, event-vectors.json beside it the
engine's answers), with a window as the step:

* a label is heard in every step that scores above `off`, which is a share of the threshold in FP32;
* steps of one label with at most `gap_steps` between them are one event;
* the event stays when its highest score, as FP16, reaches the threshold as FP16, and when it has at least
  `min_steps` steps, its gaps counted;
* its times are counted in steps, less the model's offset, inside the audio.

`event_rule` says whether a table may be used at all, and reads the rule the engine declared for it.

The table is read a piece of windows at a time, so memory does not grow with it. At most 128 bytes (sixteen
numbers of 8) are held for each score of a piece and for each label whose sound goes on in the next one;
beside them, only the events.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from typing import Final, NamedTuple

import numpy as np

from app.ml.runtime import EventTag
from app.storage.scores import WindowScores

# More than a timeline can show, or a person look through.
MAX_EVENTS: Final = 5_000
# Scores copied from the mapped file at a time; one window at least.
_SCORES_AT_ONCE: Final = 32 * 1024
# The FP32 numbers from 0 to 1 are in the order of their bits.
_BITS_OF_ONE: Final = int(np.float32(1).view(np.int32))


class TooManyEvents(ValueError):
    """More than `MAX_EVENTS` at this threshold."""


class Limits(NamedTuple):
    """The scores that decide, FP32, one for each label."""

    on: np.ndarray  # an event's highest score reaches it
    off: np.ndarray  # every score of an event is above it


class WindowRule(NamedTuple):
    """The numbers of the contract's `WindowRule`."""

    own: Limits  # of the engine's own analysis
    off_of_on: float
    min_steps: int
    gap_steps: int
    offset_ms: int
    step_s: float
    audio_s: float

    def at(self, threshold: float) -> Limits:
        """One threshold for every label the engine reports. One whose limit is above every score is
        off there, and the engine keeps it off too when it is given one threshold for all."""
        on = np.where(self.own.on > 1, self.own.on, np.float32(threshold))
        return Limits(on, on * np.float32(self.off_of_on))


class _Parts(NamedTuple):
    """Stretches of a label, from their first step to their last, each with its highest score."""

    label: np.ndarray
    first: np.ndarray
    last: np.ndarray
    peak: np.ndarray

    def take(self, which: np.ndarray) -> _Parts:
        return _Parts(*(column[which] for column in self))


def _least(table: WindowScores, labels: int) -> np.float32 | None:
    """No label that is missing from a window scored above this; None when none is missing."""
    if table.label_index is None or not table.values.size or table.values.shape[1] >= labels:
        return None
    # The highest comes first in a row, so its lowest is the last.
    return np.float32(table.values[:, -1].max())


def covers(table: WindowScores, limits: Limits) -> bool:
    """Whether the table answers these limits exactly. With only the highest scores of each window, a label
    that is not listed scored at most the lowest that is: that must not be a score that counts."""
    least = _least(table, limits.off.size)
    return least is None or bool(limits.off.min() >= least)


def lowest_threshold(table: WindowScores, rule: WindowRule) -> float:
    """The lowest threshold the table `covers`; above 1 when there is none. It is looked for among the FP32
    numbers and not worked out as a quotient, which may round to a threshold that is not covered."""
    least = _least(table, rule.own.on.size)
    if least is None:
        return 0.0
    share = np.float32(rule.off_of_on)

    def enough(bits: int) -> bool:
        return bool(np.int32(bits).view(np.float32) * share >= least)

    lowest = np.int32(bisect_left(range(_BITS_OF_ONE + 1), True, key=enough)).view(np.float32)
    # The shortest number that is this one as FP32: 0.3, not 0.30000001192092896.
    return float(str(lowest))


def find_events(
    table: WindowScores, labels: Sequence[str], rule: WindowRule, limits: Limits
) -> list[EventTag]:
    """The events by their first step, then by the place of their label in `labels`."""
    rows, width = table.values.shape
    at_once = max(1, _SCORES_AT_ONCE // max(1, width))
    steps = np.rint(table.starts / rule.step_s).astype(np.int64)
    kept: list[_Parts] = []
    going_on: _Parts | None = None
    for at in range(0, rows, at_once):
        until = at + at_once
        parts = _joined(_heard(table, steps, at, until, limits.off, going_on), rule.gap_steps)
        going_on = None
        if until < rows:
            open_ = steps[until] - parts.last - 1 <= rule.gap_steps
            going_on, parts = parts.take(open_), parts.take(~open_)
        kept.append(_kept(parts, rule, limits.on))
        if sum(p.label.size for p in kept) > MAX_EVENTS:
            raise TooManyEvents
    if not kept:
        return []
    found = _Parts(*(np.concatenate(column) for column in zip(*kept, strict=True)))
    found = found.take(np.lexsort((found.label, found.first)))
    return [
        EventTag(float(start), float(end), labels[label], float(peak))
        for label, start, end, peak in zip(
            found.label, *_seconds(found, rule), found.peak, strict=True
        )
    ]


def _heard(
    table: WindowScores,
    steps: np.ndarray,
    at: int,
    until: int,
    off: np.ndarray,
    going_on: _Parts | None,
) -> _Parts:
    """The windows from `at` to `until` in which a label is heard, after the sounds that go on from the
    piece before."""
    # FP32, or an FP16 0.3 is not 0.3.
    scores = np.array(table.values[at:until], np.float32)
    index = None if table.label_index is None else table.label_index[at:until]
    window, label = np.nonzero(scores > (off if index is None else off[index]))
    peak = scores[window, label]
    if index is not None:
        label = index[window, label].astype(np.int64)
    step = steps[at:until][window]
    heard = _Parts(label, step, step, peak)
    if going_on is None or not going_on.label.size:
        return heard
    return _Parts(*(np.concatenate(both) for both in zip(going_on, heard, strict=True)))


def _joined(parts: _Parts, gap_steps: int) -> _Parts:
    """The parts of a label with at most `gap_steps` between them as one, by label, then step. In: by step."""
    if not parts.label.size:
        return parts
    parts = parts.take(np.argsort(parts.label, kind="stable"))
    label, first, last, peak = parts
    cut = (label[1:] != label[:-1]) | (first[1:] - last[:-1] - 1 > gap_steps)
    begins = np.flatnonzero(np.concatenate(([True], cut)))
    ends = np.append(begins[1:], label.size) - 1
    return _Parts(label[begins], first[begins], last[ends], np.maximum.reduceat(peak, begins))


def _kept(parts: _Parts, rule: WindowRule, on: np.ndarray) -> _Parts:
    """The parts that are events, with the score the engine gives them: the highest, as FP16."""
    parts = parts._replace(peak=parts.peak.astype(np.float16))
    start, end = _seconds(parts, rule)
    loud = parts.peak >= on[parts.label].astype(np.float16)
    long = parts.last - parts.first + 1 >= rule.min_steps
    return parts.take(loud & long & (end > start))


def _seconds(parts: _Parts, rule: WindowRule) -> tuple[np.ndarray, np.ndarray]:
    offset_s = rule.offset_ms / 1000
    start = parts.first * rule.step_s - offset_s
    end = (parts.last + 1) * rule.step_s - offset_s
    return np.clip(start, 0, rule.audio_s), np.clip(end, 0, rule.audio_s)
