"""Olaf query output to shared-audio matches (understanding plan 3.3, A8).

`olaf query --fragmented --format json` prints one JSON object per query fragment, concatenated (not
JSON lines). Each object carries `query_offset` (where the fragment starts in the query file) and
`matches`, each with `path` (the id given to `store --with-ids`), `query_start`/`query_stop` (within
the fragment) and `reference_start`/`reference_stop` (in the stored recording). One alignment is one
offset, `reference_start - (query_offset + query_start)`; matches at about the same offset join.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

OFFSET_TOLERANCE_S = 0.5
DUPLICATE_COVERAGE = 0.8
OVERLAP_MIN_S = 10.0
MAX_CLIP_HITS = 50

KIND_FLIP = {
    "duplicate": "duplicate",
    "contains": "contained_in",
    "contained_in": "contains",
    "overlap": "overlap",
}


@dataclass(frozen=True)
class Alignment:
    """Audio a query shares with one stored recording at one offset."""

    other: str
    offset_s: float  # other time = query time + offset
    start_s: float
    end_s: float
    other_start_s: float
    other_end_s: float
    count: int


@dataclass(frozen=True)
class Match:
    other: str
    kind: str
    start_s: float
    end_s: float
    other_start_s: float
    other_end_s: float
    score: float


def parse(stdout: str) -> list[dict[str, Any]]:
    """The concatenated JSON objects Olaf prints, one per query fragment."""
    decoder = json.JSONDecoder()
    out: list[dict[str, Any]] = []
    pos = 0
    text = stdout.strip()
    while pos < len(text):
        obj, end = decoder.raw_decode(text, pos)
        if isinstance(obj, dict):
            out.append(obj)
        pos = end
        while pos < len(text) and text[pos].isspace():
            pos += 1
    return out


def _hits(
    results: Sequence[dict[str, Any]],
) -> Iterator[tuple[str, float, float, float, float, int]]:
    for res in results:
        base = float(res.get("query_offset", 0.0))
        for m in res.get("matches", []):
            yield (
                str(m["path"]),
                base + float(m["query_start"]),
                base + float(m["query_stop"]),
                float(m["reference_start"]),
                float(m["reference_stop"]),
                int(m.get("match_count", 1)),
            )


def alignments(results: Sequence[dict[str, Any]]) -> list[Alignment]:
    """Group the matches by stored recording and offset (within OFFSET_TOLERANCE_S)."""
    groups: dict[str, list[list[tuple[float, float, float, float, int]]]] = {}
    for other, q0, q1, r0, r1, count in sorted(_hits(results), key=lambda h: (h[0], h[3] - h[1])):
        clusters = groups.setdefault(other, [])
        offset = r0 - q0
        if clusters and abs((clusters[-1][-1][2] - clusters[-1][-1][0]) - offset) <= (
            OFFSET_TOLERANCE_S
        ):
            clusters[-1].append((q0, q1, r0, r1, count))
        else:
            clusters.append([(q0, q1, r0, r1, count)])
    out: list[Alignment] = []
    for other, clusters in groups.items():
        for c in clusters:
            weight = sum(h[4] for h in c)
            offset = sum((h[2] - h[0]) * h[4] for h in c) / max(weight, 1)
            # One offset for both sides: each side's own extremes can come from different matches.
            start = max(min(h[0] for h in c), -offset)
            end = max(h[1] for h in c)
            out.append(
                Alignment(
                    other=other,
                    offset_s=round(offset, 3),
                    start_s=round(start, 3),
                    end_s=end,
                    other_start_s=round(start + offset, 3),
                    other_end_s=round(end + offset, 3),
                    count=weight,
                )
            )
    return out


def classify(align: Alignment, duration_s: float, other_duration_s: float) -> Match | None:
    """duplicate when both sides are at least 80 % covered at one offset, contains/contained_in
    when one side is, overlap when at least 10 s match; otherwise no match. The covered share is
    measured over the span the matches reach (fingerprints sit at peaks, not on every frame)."""
    mine = (align.end_s - align.start_s) / duration_s if duration_s > 0 else 0.0
    theirs = (
        (align.other_end_s - align.other_start_s) / other_duration_s
        if other_duration_s > 0
        else 0.0
    )
    if mine >= DUPLICATE_COVERAGE and theirs >= DUPLICATE_COVERAGE:
        kind = "duplicate"
    elif theirs >= DUPLICATE_COVERAGE:
        kind = "contains"
    elif mine >= DUPLICATE_COVERAGE:
        kind = "contained_in"
    elif align.end_s - align.start_s >= OVERLAP_MIN_S:
        kind = "overlap"
    else:
        return None
    return Match(
        other=align.other,
        kind=kind,
        start_s=round(align.start_s, 3),
        end_s=round(align.end_s, 3),
        other_start_s=round(align.other_start_s, 3),
        other_end_s=round(align.other_end_s, 3),
        score=round(min(1.0, max(mine, theirs)), 3),
    )


def recording_matches(
    results: Sequence[dict[str, Any]],
    self_id: str,
    duration_s: float,
    durations: dict[str, float],
) -> list[Match]:
    """Matches of a whole recording against the index; stored ids missing from `durations` (deleted
    recordings) and the recording itself are dropped. The best alignment per start time wins."""
    best: dict[tuple[str, float], Match] = {}
    for align in alignments(results):
        if align.other == self_id or align.other not in durations:
            continue
        match = classify(align, duration_s, durations[align.other])
        if match is None:
            continue
        key = (match.other, match.start_s)
        if key not in best or match.score > best[key].score:
            best[key] = match
    return sorted(best.values(), key=lambda m: (-m.score, m.other, m.start_s))


def reverse(match: Match, self_id: str) -> Match:
    """The same shared audio seen from the other recording."""
    return Match(
        other=self_id,
        kind=KIND_FLIP[match.kind],
        start_s=match.other_start_s,
        end_s=match.other_end_s,
        other_start_s=match.start_s,
        other_end_s=match.end_s,
        score=match.score,
    )


@dataclass(frozen=True)
class ClipHit:
    other: str
    start_s: float  # where the clip sits in the stored recording
    end_s: float
    offset_s: float
    score: float  # share of the clip that matched
    count: int


def clip_hits(
    results: Sequence[dict[str, Any]], clip_duration_s: float, known: set[str]
) -> list[ClipHit]:
    """Where a short clip occurs in the library, best first, at most MAX_CLIP_HITS."""
    hits = [
        ClipHit(
            other=a.other,
            start_s=round(max(0.0, a.offset_s), 3),
            end_s=round(a.offset_s + clip_duration_s, 3),
            offset_s=a.offset_s,
            score=round(min(1.0, (a.end_s - a.start_s) / max(clip_duration_s, 1e-6)), 3),
            count=a.count,
        )
        for a in alignments(results)
        if a.other in known
    ]
    hits.sort(key=lambda h: (-h.count, -h.score))
    return hits[:MAX_CLIP_HITS]
