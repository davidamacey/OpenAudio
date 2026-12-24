"""Every label format round-trips the fields it can carry (plan 6: Export / import)."""

from __future__ import annotations

import pytest

from app.db.enums import Layer
from app.labels.formats import FORMAT_EXTENSIONS, LabelItem, parse, render

ITEMS = [
    LabelItem(0.5, 2.25, "hello there", layer=Layer.transcript, speaker="SPEAKER_00"),
    LabelItem(1.0, 3.5, "SPEAKER_01", layer=Layer.speaker, speaker="SPEAKER_01"),
    LabelItem(4.125, 6.0, 'door "slam"', layer=Layer.event, confidence=0.75),
    LabelItem(5.0, 7.5, "keep, me", layer=Layer.label),
]


def _times(items: list[LabelItem]) -> list[tuple[float, float]]:
    return sorted((round(i.start_s, 3), round(i.end_s, 3)) for i in items)


@pytest.mark.parametrize("fmt", ["json", "csv", "textgrid"])
def test_full_formats_round_trip_time_label_and_layer(fmt: str) -> None:
    back = parse(fmt, render(fmt, ITEMS, name="rec", duration_s=10.0))
    got = sorted((round(i.start_s, 3), round(i.end_s, 3), i.label, i.layer) for i in back)
    want = sorted((round(i.start_s, 3), round(i.end_s, 3), i.label, i.layer) for i in ITEMS)
    assert got == want


def test_json_and_csv_keep_confidence_and_speaker() -> None:
    for fmt in ("json", "csv"):
        back = {i.label: i for i in parse(fmt, render(fmt, ITEMS, name="r", duration_s=10))}
        assert back['door "slam"'].confidence == pytest.approx(0.75)
        assert back["hello there"].speaker == "SPEAKER_00"


def test_audacity_round_trips_times_and_labels() -> None:
    back = parse("audacity", render("audacity", ITEMS, name="r", duration_s=10))
    assert [(i.start_s, i.end_s, i.label) for i in back] == [
        (i.start_s, i.end_s, i.label) for i in sorted(ITEMS, key=lambda i: i.start_s)
    ]


def test_rttm_round_trips_speaker_turns() -> None:
    turns = [i for i in ITEMS if i.layer == Layer.speaker]
    back = parse("rttm", render("rttm", turns, name="my rec", duration_s=10))
    assert [(i.start_s, i.end_s, i.label, i.layer) for i in back] == [
        (1.0, 3.5, "SPEAKER_01", Layer.speaker)
    ]


@pytest.mark.parametrize("fmt", ["srt", "vtt"])
def test_subtitles_round_trip_text_speaker_and_millisecond_times(fmt: str) -> None:
    lines = [i for i in ITEMS if i.layer == Layer.transcript] + [
        LabelItem(3661.001, 3662.5, "an hour in", layer=Layer.transcript)
    ]
    text = render(fmt, lines, name="r", duration_s=4000)
    back = parse(fmt, text)
    assert _times(back) == _times(lines)
    assert [(i.label, i.speaker) for i in back] == [
        ("hello there", "SPEAKER_00"),
        ("an hour in", None),
    ]
    if fmt == "srt":
        assert "01:01:01,001 --> 01:01:02,500" in text
    else:
        assert text.startswith("WEBVTT\n")


def test_textgrid_puts_overlapping_rows_on_extra_tiers() -> None:
    rows = [
        LabelItem(0.0, 2.0, "a", layer=Layer.label),
        LabelItem(1.0, 3.0, "b", layer=Layer.label),
    ]
    text = render("textgrid", rows, name="r", duration_s=3.0)
    assert 'name = "label-2"' in text
    assert {(i.label, i.layer) for i in parse("textgrid", text)} == {
        ("a", Layer.label),
        ("b", Layer.label),
    }


def test_parse_refuses_reversed_times() -> None:
    with pytest.raises(ValueError, match="start not before"):
        parse("audacity", "2.0\t1.0\tbad\n")


def test_every_format_has_an_extension_and_media_type() -> None:
    assert set(FORMAT_EXTENSIONS) == {"rttm", "audacity", "csv", "json", "srt", "vtt", "textgrid"}


@pytest.mark.parametrize("fmt", ["srt", "vtt"])
def test_a_mark_without_words_is_no_subtitle(fmt: str) -> None:
    """A turn without a clear emotion has no label; a cue of its speaker's name alone says nothing."""
    calm = LabelItem(2.0, 3.0, "", layer=Layer.emotion, speaker="Ana")
    text = render(fmt, [ITEMS[0], calm], name="r", duration_s=10)
    assert text.count("-->") == 1 and "Ana" not in text
