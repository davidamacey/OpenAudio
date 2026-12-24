"""Pure post-processing shared by the analysis handlers (no I/O, unit tested)."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import accumulate, islice
from typing import Protocol

from app.ml.runtime import EventTag, Span, Turn, Word


@dataclass(frozen=True)
class Window:
    start_s: float
    end_s: float
    probs: dict[str, float]


def windows(duration_s: float, size_s: float, hop_s: float) -> list[Span]:
    """Analysis windows covering [0, duration); the last one ends at the duration."""
    if duration_s <= 0:
        return []
    out: list[Span] = []
    start = 0.0
    while start < duration_s:
        end = min(duration_s, start + size_s)
        out.append(Span(start, end))
        if end >= duration_s:
            break
        start += hop_s
    return out


def merge_events(scored: Sequence[Window], threshold: float, top_k: int = 5) -> list[EventTag]:
    """Per window keep the top_k classes at or above threshold, then join consecutive windows of
    the same class into one event with the highest confidence seen."""
    open_events: dict[str, EventTag] = {}
    done: list[EventTag] = []
    for win in scored:
        ranked = sorted(win.probs.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
        active = {label: p for label, p in ranked if p >= threshold}
        for label in list(open_events):
            if label not in active:
                done.append(open_events.pop(label))
        for label, p in active.items():
            ev = open_events.get(label)
            if ev is not None and win.start_s <= ev.end_s + 1e-6:
                open_events[label] = EventTag(
                    ev.start_s, max(ev.end_s, win.end_s), label, max(ev.confidence, p)
                )
            else:
                if ev is not None:
                    done.append(ev)
                open_events[label] = EventTag(win.start_s, win.end_s, label, p)
    done.extend(open_events.values())
    return sorted(done, key=lambda e: (e.start_s, -e.confidence, e.label))


def overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


class Timed(Protocol):
    """Anything with a time range: a transcript segment, a stored annotation or a word."""

    @property
    def start_s(self) -> float: ...
    @property
    def end_s(self) -> float: ...


def assign_speakers(
    items: Sequence[Timed], turns: Sequence[tuple[float, float, int | None]]
) -> list[int | None]:
    """For each span, the speaker whose turn overlaps it most; the nearest turn when none does (one
    that starts more than 30 s after it is not near). Of equal ones the earliest."""
    ordered = sorted(turns, key=lambda t: t[:2])
    starts = [t[0] for t in ordered]
    # The latest end of the turns up to each: how far back a turn can still reach into a span.
    reach = list(accumulate((t[1] for t in ordered), max))
    out: list[int | None] = []
    for item in items:
        best: tuple[float, int | None] = (0.0, None)
        nearest: tuple[float, int | None] = (float("inf"), None)
        # Backwards, so a long recording is not walked from its start for every span.
        for i in reversed(range(bisect_right(starts, item.end_s + 30))):
            before = item.start_s - reach[i]
            if before >= 0 and (best[0] > 0 or before > nearest[0]):
                break
            t0, t1, speaker = ordered[i]
            shared = overlap(item.start_s, item.end_s, t0, t1)
            if shared > 0 and shared >= best[0]:
                best = (shared, speaker)
            gap = max(t0 - item.end_s, item.start_s - t1, 0.0)
            if gap <= nearest[0]:
                nearest = (gap, speaker)
        out.append(best[1] if best[0] > 0 else nearest[1])
    return out


def covering_speakers(
    items: Sequence[Timed], turns: Sequence[tuple[float, float, int | None]]
) -> list[int | None]:
    """For each span, the speaker of the turn its middle lies in, or None where there is none. Of several
    the one that starts last."""
    ordered = sorted((t for t in turns if t[2] is not None), key=lambda t: t[:2])
    starts = [t[0] for t in ordered]
    reach = list(accumulate((t[1] for t in ordered), max))
    out: list[int | None] = []
    for item in items:
        middle = (item.start_s + item.end_s) / 2
        found = None
        for i in reversed(range(bisect_right(starts, middle))):
            if reach[i] <= middle:
                break
            if ordered[i][1] > middle:
                found = ordered[i][2]
                break
        out.append(found)
    return out


Spoken = Sequence[tuple[Timed, Sequence[Timed]]]  # each segment, or mark, and its words
Who = list[tuple[int | None, list[int | None]]]  # the speaker of each, and of each word


def by_turns(spoken: Spoken, turns: Sequence[tuple[float, float, int | None]]) -> Who:
    """Who said each segment and each of its words, by `assign_speakers`."""
    whole = assign_speakers([segment for segment, _ in spoken], turns)
    each = iter(assign_speakers([word for _, words in spoken for word in words], turns))
    return [
        (speaker, list(islice(each, len(words))))
        for speaker, (_, words) in zip(whole, spoken, strict=True)
    ]


def by_hand_first(
    spoken: Spoken, who: Who, by_hand: Sequence[tuple[float, float, int | None]]
) -> Who:
    """`who`, corrected by the turns a person made: of the words in the middle of one, and of a segment with
    such a word, which is of whoever says most of it. The one place where this rule is."""
    if not by_hand:
        return who
    wholes = covering_speakers([segment for segment, _ in spoken], by_hand)
    each = iter(covering_speakers([word for _, words in spoken for word in words], by_hand))
    out: Who = []
    for (_, words), covered, (speaker, speakers) in zip(spoken, wholes, who, strict=True):
        hand = list(islice(each, len(words)))
        said = [h if h is not None else s for h, s in zip(hand, speakers, strict=True)]
        if any(h is not None for h in hand):
            seconds: dict[int | None, float] = defaultdict(float)
            for word, said_by in zip(words, said, strict=True):
                seconds[said_by] += word.end_s - word.start_s
            speaker = max(seconds, key=lambda k: seconds[k])
        elif not words and covered is not None:
            speaker = covered
        out.append((speaker, said))
    return out


@dataclass(frozen=True)
class Passes[New]:
    """`same`: old speaker -> the new one who is the same person. `split`: the old ones of these who are more
    than one new speaker."""

    same: dict[int, New]
    split: set[int]


def compare_passes[New: (int, str)](
    old: Sequence[tuple[float, float, int | None]], new: Sequence[tuple[float, float, New]]
) -> Passes[New]:
    """Two passes over one recording found the same person where each has more time in common with the other
    than with anybody else, and at least half of what the one who speaks less says. Who else of the new
    speakers says at least half of what he says in the time of an old one is a part of that one."""
    seconds: dict[New, float] = defaultdict(float)
    shared: dict[tuple[int, New], float] = defaultdict(float)
    later = sorted(new, key=lambda t: t[:2])
    starts = [t[0] for t in later]
    reach = list(accumulate((t[1] for t in later), max))
    for start, end, speaker in later:
        seconds[speaker] += end - start
    of_old: dict[int, float] = defaultdict(float)
    for start, end, known in old:
        if known is None:
            continue
        of_old[known] += end - start
        for i in reversed(range(bisect_right(starts, end))):
            if reach[i] <= start:
                break
            t0, t1, other = later[i]
            if (common := overlap(start, end, t0, t1)) > 0:
                shared[known, other] += common
    best_new: dict[int, New] = {}
    best_old: dict[New, int] = {}
    for (a, b), _ in sorted(shared.items(), key=lambda kv: (-kv[1], kv[0])):
        best_new.setdefault(a, b)
        best_old.setdefault(b, a)
    same = {
        a: b
        for a, b in best_new.items()
        if best_old[b] == a and shared[a, b] >= min(of_old[a], seconds[b]) / 2
    }
    parts = {
        a
        for b, a in best_old.items()
        if a in same and same[a] != b and shared[a, b] >= seconds[b] / 2
    }
    return Passes(same, parts)


def emotion_spans(
    turns: Sequence[tuple[float, float, int | None]], min_s: float, max_s: float
) -> list[tuple[float, float, int | None]]:
    """Turns cut into pieces of at most max_s; pieces shorter than min_s are dropped (no row)."""
    out = []
    for t0, t1, spk in turns:
        start = t0
        while t1 - start >= min_s:
            end = min(t1, start + max_s)
            if t1 - end < min_s:
                end = t1
            out.append((start, end, spk))
            start = end
    return out


def speaker_stats(turns: Sequence[Turn]) -> dict[str, tuple[float, int]]:
    """label -> (seconds of speech, number of turns)."""
    seconds: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    for t in turns:
        seconds[t.speaker] += t.end_s - t.start_s
        counts[t.speaker] += 1
    return {k: (seconds[k], counts[k]) for k in seconds}


def words_in(words: Sequence[Word], start_s: float, end_s: float) -> list[Word]:
    return [w for w in words if w.start_s >= start_s - 1e-6 and w.end_s <= end_s + 1e-6]


def merged_spans(turns: Sequence[tuple[float, float, int | None]]) -> list[tuple[float, float]]:
    """Speech stretches with overlapping turns (two speakers at once) joined into one."""
    out: list[tuple[float, float]] = []
    for start, end, _ in sorted(turns):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out
