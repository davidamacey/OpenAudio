"""Olaf output to matches (understanding plan A8): the real query fixture, coverage classes, both
directions, unknown ids dropped."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.analysis.matches import (
    alignments,
    clip_hits,
    parse,
    recording_matches,
    reverse,
)

FIXTURE = Path(__file__).parent / "fixtures" / "olaf_query.json"


def fragment(offset: float, *matches: dict[str, Any]) -> dict[str, Any]:
    return {"query_offset": offset, "matches": list(matches)}


def hit(path: str, q0: float, q1: float, r0: float, r1: float, n: int = 20) -> dict[str, Any]:
    return {
        "path": path,
        "query_start": q0,
        "query_stop": q1,
        "reference_start": r0,
        "reference_stop": r1,
        "match_count": n,
    }


def test_the_real_olaf_output_parses_to_one_alignment() -> None:
    results = parse(FIXTURE.read_text())
    assert len(results) == 1
    (align,) = alignments(results)
    assert align.other == "rec-a"
    assert align.offset_s == pytest.approx(3.0, abs=0.01)
    hits = clip_hits(results, 6.0, {"rec-a"})
    assert hits[0].other == "rec-a" and hits[0].start_s == pytest.approx(3.0, abs=0.01)


def test_concatenated_fragment_objects_parse() -> None:
    text = json.dumps(fragment(0.0), indent=2) + "\n" + json.dumps(fragment(25.0), indent=2)
    assert [r["query_offset"] for r in parse(text)] == [0.0, 25.0]


def test_a_trimmed_re_encode_is_a_duplicate_with_its_offset() -> None:
    # The query is the other recording trimmed by 1 s: query t maps to reference t + 1.
    results = [
        fragment(0.0, hit("b", 0.4, 29.6, 1.4, 30.6)),
        fragment(25.0, hit("b", 0.2, 33.8, 26.2, 59.8)),
    ]
    (m,) = recording_matches(results, "a", 59.0, {"b": 60.0})
    assert m.kind == "duplicate" and m.other == "b"
    assert m.other_start_s - m.start_s == pytest.approx(1.0, abs=0.1)
    back = reverse(m, "a")
    assert back.kind == "duplicate" and back.other == "a" and back.start_s == m.other_start_s


def test_contains_and_contained_in_are_mirror_images() -> None:
    # A 20 s excerpt of a 300 s recording: the long one contains it.
    results = [fragment(0.0, hit("short", 100.5, 119.5, 0.5, 19.5))]
    (m,) = recording_matches(results, "long", 300.0, {"short": 20.0})
    assert m.kind == "contains"
    assert reverse(m, "long").kind == "contained_in"


def test_overlap_needs_ten_seconds() -> None:
    long_part = [fragment(0.0, hit("b", 50.0, 62.0, 0.0, 12.0))]
    short_part = [fragment(0.0, hit("b", 50.0, 55.0, 0.0, 5.0))]
    assert recording_matches(long_part, "a", 300.0, {"b": 300.0})[0].kind == "overlap"
    assert recording_matches(short_part, "a", 300.0, {"b": 300.0}) == []


def test_unknown_ids_and_the_recording_itself_are_dropped() -> None:
    results = [fragment(0.0, hit("gone", 0, 60, 0, 60), hit("a", 0, 60, 0, 60))]
    assert recording_matches(results, "a", 60.0, {"b": 60.0}) == []


def test_matches_at_different_offsets_stay_apart() -> None:
    results = [fragment(0.0, hit("b", 0, 12, 100, 112), hit("b", 30, 42, 10, 22))]
    found = {round(a.offset_s) for a in alignments(results)}
    assert found == {100, -20}


def test_clip_hits_rank_by_matched_fingerprints_and_skip_unknown() -> None:
    results = [fragment(0.0, hit("x", 0, 9, 180, 189, n=40), hit("y", 0, 3, 5, 8, n=4))]
    hits = clip_hits(results, 10.0, {"x", "y"})
    assert [h.other for h in hits] == ["x", "y"]
    assert hits[0].start_s == pytest.approx(180.0)
    assert clip_hits(results, 10.0, {"y"})[0].other == "y"


def test_an_alignment_reports_the_two_sides_at_its_one_offset() -> None:
    def hit(query: float, reference: float, count: int) -> dict[str, object]:
        return {
            "path": "a",
            "query_start": query,
            "query_stop": query + 20,
            "reference_start": reference,
            "reference_stop": reference + 20,
            "match_count": count,
        }

    # Olaf's first fingerprints on each side can come from different partial matches.
    (found,) = alignments([{"matches": [hit(0.104, 1.104, 500), hit(0.096, 0.656, 5)]}])
    assert found.other_start_s - found.start_s == pytest.approx(found.offset_s, abs=1e-3)
    assert found.other_end_s - found.end_s == pytest.approx(found.offset_s, abs=1e-3)
