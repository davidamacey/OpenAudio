"""The ask engines' context (understanding plan A10): budget, cut marker, range, read prompt."""

from __future__ import annotations

from app.analysis.ask_context import (
    READ_SYSTEM,
    Line,
    Material,
    build,
    clock,
    read_messages,
)


def material(segments: int) -> Material:
    return Material(
        name="meeting",
        duration_s=3700.0,
        transcript=[
            Line(i * 10.0, i * 10.0 + 9.0, f"sentence number {i} about the budget", "Ann")
            for i in range(segments)
        ],
        events=[Line(5.0, 8.0, "Dog (0.91)")],
        speakers=["Ann", "Bob"],
        quality="speech MOS 3.9 of 5",
    )


def test_everything_fits_when_the_budget_allows() -> None:
    text = build(material(5), 10_000)
    assert "sentence number 4" in text and "shown" not in text
    assert "[0:05-0:08] Dog (0.91)" in text
    assert "Speakers: Ann, Bob." in text


def test_a_long_transcript_is_cut_with_a_marker_inside_the_budget() -> None:
    text = build(material(2000), 4000)
    assert len(text) <= 4000
    assert "of 2000 transcript segments shown" in text
    assert "sentence number 0 " in text


def test_a_range_keeps_only_what_overlaps_it() -> None:
    text = build(material(30), 10_000, start_s=100.0, end_s=125.0)
    assert "sentence number 10 " in text and "sentence number 12 " in text
    assert "sentence number 9 " not in text and "sentence number 13 " not in text
    assert "Sound events: none found." in text


def test_the_read_prompt_says_it_did_not_hear_the_audio() -> None:
    messages = read_messages("Is there a dog?", "ctx")
    assert messages[0]["role"] == "system" and "did not hear the audio" in READ_SYSTEM
    assert "does not contain the answer" in messages[0]["content"]
    assert messages[1]["content"].endswith("Question: Is there a dog?")


def test_clock_formats_minutes_and_hours() -> None:
    assert clock(65.4) == "1:05" and clock(3725) == "1:02:05"
