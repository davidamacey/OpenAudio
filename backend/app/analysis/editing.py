"""Pure planning for trim and split (which spans to keep), from speech regions. Unit tested."""

from __future__ import annotations

import itertools
from collections.abc import Sequence

Spans = list[tuple[float, float]]


def _merged(regions: Sequence[tuple[float, float]]) -> Spans:
    out: Spans = []
    for start, end in sorted(regions):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def trim_plan(
    regions: Sequence[tuple[float, float]],
    duration_s: float,
    *,
    edges: bool,
    max_pause_s: float | None,
    pad_s: float,
) -> Spans:
    """Spans to keep: silence before the first and after the last speech goes when `edges`;
    every pause longer than `max_pause_s` is shortened to `max_pause_s` (half kept on each side)."""
    speech = _merged(regions)
    if not speech:
        return []
    first = max(0.0, speech[0][0] - pad_s) if edges else 0.0
    last = min(duration_s, speech[-1][1] + pad_s) if edges else duration_s
    if max_pause_s is None:
        return [(first, last)] if last > first else []
    keep: Spans = []
    cursor = first
    for (_, end), (nxt, _) in itertools.pairwise(speech):
        gap = nxt - end
        if gap > max_pause_s:
            keep.append((cursor, end + max_pause_s / 2))
            cursor = nxt - max_pause_s / 2
    keep.append((cursor, last))
    return [(a, b) for a, b in keep if b > a]


def split_plan(
    regions: Sequence[tuple[float, float]],
    duration_s: float,
    *,
    min_pause_s: float,
    min_clip_s: float,
    max_clip_s: float,
    pad_s: float,
) -> Spans:
    """Clips of speech separated by pauses of at least `min_pause_s`; a clip longer than
    `max_clip_s` is cut at its longest inner pause, else hard at `max_clip_s`; clips shorter than
    `min_clip_s` are dropped."""
    speech = _merged(regions)
    groups: list[Spans] = []
    for region in speech:
        if groups and region[0] - groups[-1][-1][1] < min_pause_s:
            groups[-1].append(region)
        else:
            groups.append([region])
    clips: Spans = []
    for group in groups:
        clips.extend(_fit(group, max_clip_s))
    padded = [(max(0.0, a - pad_s), min(duration_s, b + pad_s)) for a, b in clips]
    return [(a, b) for a, b in padded if b - a >= min_clip_s]


def _fit(group: Spans, max_clip_s: float) -> Spans:
    start, end = group[0][0], group[-1][1]
    if end - start <= max_clip_s:
        return [(start, end)]
    if len(group) > 1:
        gaps = [(group[i + 1][0] - group[i][1], i) for i in range(len(group) - 1)]
        _, cut = max(gaps)
        return _fit(group[: cut + 1], max_clip_s) + _fit(group[cut + 1 :], max_clip_s)
    out: Spans = []
    cursor = start
    while end - cursor > max_clip_s:
        out.append((cursor, cursor + max_clip_s))
        cursor += max_clip_s
    out.append((cursor, end))
    return out
