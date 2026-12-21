"""Language per segment and transcription routing (understanding plan A5)."""

from __future__ import annotations

import pytest

from app.analysis.language_routing import (
    LangSpan,
    plan_chunks,
    smooth,
    vote,
    window_plan,
)

PARAKEET = {"en", "de", "fr"}


def span(start: float, end: float, lang: str, conf: float = 0.9) -> LangSpan:
    return LangSpan(start, end, lang, conf, {lang: conf})


def chunks(spans: list[LangSpan]) -> list[tuple[float, float, str, str]]:
    return [
        (c.start_s, c.end_s, c.language, c.model_key)
        for c in plan_chunks(spans, PARAKEET, parakeet_key="parakeet", whisper_key="whisper")
    ]


def test_windows_cover_each_segment_and_skip_slivers() -> None:
    assert window_plan([(0.0, 5.0), (6.0, 6.4), (10.0, 12.0)]) == [
        (0.0, 3.0),
        (1.0, 4.0),
        (2.0, 5.0),
        (10.0, 12.0),
    ]


def test_vote_finds_the_boundary_to_the_second() -> None:
    windows = window_plan([(0.0, 20.0)])
    scored = [
        (a, b, {"en": 0.9, "de": 0.1} if (a + b) / 2 < 10 else {"en": 0.1, "de": 0.9})
        for a, b in windows
    ]
    spans = vote([(0.0, 20.0)], scored)
    assert [s.language for s in spans] == ["en", "de"]
    assert abs(spans[0].end_s - 10.0) <= 1.0
    assert set(spans[0].scores) <= {"en", "de"}


def test_a_short_unsure_span_takes_its_longer_neighbours_language() -> None:
    out = smooth([span(0, 10, "en"), span(10, 12, "nl", 0.4), span(12, 14, "de")])
    assert [(s.start_s, s.end_s, s.language) for s in out] == [(0, 12, "en"), (12, 14, "de")]


def test_a_short_sure_span_keeps_its_language() -> None:
    out = smooth([span(0, 10, "en"), span(10, 12, "de", 0.95), span(12, 20, "en")])
    assert [s.language for s in out] == ["en", "de", "en"]


def test_a_brief_language_in_a_recording_is_taken_for_a_misreading() -> None:
    spans = [
        span(0, 20, "de"),
        span(20, 23, "cy", 0.75),
        span(23, 27, "sl", 0.5),
        span(27, 40, "de"),
    ]
    assert [s.language for s in smooth(spans)] == ["de"]
    sure = [span(0, 20, "de"), span(20, 23, "en", 0.95), span(23, 40, "de")]
    assert [s.language for s in smooth(sure)] == ["de", "en", "de"]


def test_small_gaps_merge_and_large_ones_do_not() -> None:
    out = smooth([span(0, 5, "en"), span(12, 14, "en"), span(25, 28, "en")])
    assert [(s.start_s, s.end_s) for s in out] == [(0, 14), (25, 28)]


def test_one_language_is_one_chunk_over_the_whole_speech() -> None:
    assert chunks([span(1, 5, "en"), span(8, 20, "en")]) == [(0.5, 20.5, "en", "parakeet")]


def test_languages_route_to_their_transcriber_and_split_at_the_midpoint() -> None:
    out = chunks([span(0, 10, "de"), span(11, 30, "th")])
    assert out == [(0.0, 10.5, "de", "parakeet"), (10.5, 30.5, "th", "whisper")]


@pytest.mark.parametrize("short", [0.5, 1.9])
def test_no_chunk_is_shorter_than_two_seconds(short: float) -> None:
    out = chunks([span(0, 10, "en"), span(10, 10 + short, "de", 0.99), span(12, 20, "fr")])
    assert all(b - a >= 2.0 for a, b, _, _ in out)
    assert [c[2] for c in out] == ["en", "fr"]
