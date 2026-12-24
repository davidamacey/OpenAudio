"""The engine's voice measures as those of a speaker: what is unknown stays unknown, and every figure counts
by the time it was measured on."""

from __future__ import annotations

from typing import Any

import pytest

from app.analysis.voice import Measurement, summarize
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_result import Found, read_slot, slot_ends
from app.schemas.speakers import VoiceStats
from app.schemas.understanding import VoiceSummary
from tests.engine.analysis_samples import report

# As the Measure tab and stored results have them.
KEYS = {
    "f0_median_hz",
    "f0_min_hz",
    "f0_max_hz",
    "f1_hz",
    "f2_hz",
    "f3_hz",
    "hnr_db",
    "jitter_pct",
    "shimmer_pct",
    "voiced_fraction",
    "measured_s",
}
VOICE = {
    "pitch_min_hz": 90.0,
    "pitch_max_hz": 210.0,
    "voiced_share": 0.5,
    "jitter": 0.01,
    "shimmer": 0.04,
    "hnr_db": 12.0,
    "f1_hz": 500.0,
    "f2_hz": 1500.0,
    "f3_hz": 2500.0,
}
DELIVERY = {"pitch_hz": 120.0, "pitch_spread_st": 5.0, "loudness_db": -20.0}


def turn(
    start_s: float = 0.0,
    end_s: float = 10.0,
    voice: dict[str, Any] | None = None,
    **delivery: float,
) -> pb.TurnVoice:
    return pb.TurnVoice(
        id="t",
        start_s=start_s,
        end_s=end_s,
        voice=pb.VoiceReport(**(VOICE if voice is None else voice)),
        delivery=pb.Delivery(**(delivery or DELIVERY)),
    )


def read(*turns: pb.TurnVoice) -> Found:
    analysis = pb.Analysis(slots=[report("delivery")], turns=turns)
    return read_slot(slot_ends(analysis)["delivery"], analysis, [])


def measured(*turns: pb.TurnVoice) -> list[Measurement]:
    voices = read(*turns).voices
    assert voices is not None
    return [m for _, m in voices]


def test_keys_are_unchanged() -> None:
    """With the values of one turn, in the units they had: jitter and shimmer in percent."""
    summary = summarize(measured(turn())).as_dict()
    assert summary.keys() >= KEYS
    assert set(VoiceSummary.model_fields) | {"measured_s"} == KEYS
    assert {k: summary[k] for k in KEYS} == {
        "f0_median_hz": 120.0,
        "f0_min_hz": 90.0,
        "f0_max_hz": 210.0,
        "f1_hz": 500.0,
        "f2_hz": 1500.0,
        "f3_hz": 2500.0,
        "hnr_db": 12.0,
        "jitter_pct": 1.0,
        "shimmer_pct": 4.0,
        "voiced_fraction": 0.5,
        "measured_s": 10.0,
    }
    assert {k: v for k, v in summary.items() if k not in KEYS} == {
        "pitch_spread_st": 5.0,
        "loudness_db": -20.0,
    }
    assert set(summary) | {"source", "rules_version"} == set(VoiceStats.model_fields)


def test_missing_measure_is_null() -> None:
    """A whispering voice has no pitch, and nothing that hangs on one. It was measured all the same."""
    summary = summarize(measured(turn(voice={"voiced_share": 0.0}, loudness_db=-38.0))).as_dict()
    known = {"voiced_fraction": 0.0, "measured_s": 10.0, "loudness_db": -38.0}
    assert summary == dict.fromkeys(summary, None) | known


@pytest.mark.parametrize("name", [n for n in VOICE if n != "voiced_share"])
def test_one_missing_measure_leaves_the_others(name: str) -> None:
    whole = summarize(measured(turn())).as_dict()
    cut = summarize(measured(turn(voice={k: v for k, v in VOICE.items() if k != name}))).as_dict()
    [gone] = [k for k in whole if whole[k] != cut[k]]
    assert cut[gone] is None


def test_a_turn_without_a_report_is_no_time_measured() -> None:
    """Too short, silent, or its time was up: not ten seconds without a voice."""
    found = read(turn(), turn(10, 20, voice={}))
    assert found.count == 1 and "in 1 turns (median pitch 120 Hz" in found.said
    parts = measured(turn(), turn(10, 20, voice={}))
    assert (summarize(parts).measured_s, summarize(parts).voiced_fraction) == (10.0, 0.5)
    assert read(turn(voice={})).said == "No voice could be measured."


def test_summary_weights_by_voiced_time() -> None:
    """10 s, half of it voiced, against 20 s with one voiced second in ten."""
    parts = measured(
        turn(voice=VOICE),
        turn(10, 30, voice={**VOICE, "voiced_share": 0.1, "hnr_db": 5.0, "jitter": 0.03}),
    )
    summary = summarize(parts)
    assert summary.hnr_db == pytest.approx((12 * 5 + 5 * 2) / 7, abs=1e-3)
    assert summary.jitter_pct == pytest.approx((1 * 5 + 3 * 2) / 7, abs=1e-3)
    assert summary.voiced_fraction == pytest.approx(7 / 30, abs=1e-3)


def test_a_long_turn_counts_the_minute_that_was_measured() -> None:
    """Ten minutes, of which the report covers the first: as much as another minute, not ten times that."""
    parts = measured(
        turn(0, 600, voice={**VOICE, "voiced_share": 1.0, "hnr_db": 10.0}),
        turn(600, 660, voice={**VOICE, "voiced_share": 1.0, "hnr_db": 20.0}),
    )
    summary = summarize(parts)
    assert (summary.hnr_db, summary.measured_s, summary.voiced_fraction) == (15.0, 120.0, 1.0)


def test_the_median_of_turns_is_that_of_the_voiced_time() -> None:
    """Three short turns at 200 Hz do not outvote a long one at 100."""
    long = turn(0, 40, pitch_hz=100.0)
    short = [turn(40 + i, 41 + i, pitch_hz=200.0) for i in range(3)]
    assert summarize(measured(long, *short)).f0_median_hz == 100.0


def test_loudness_is_of_the_whole_turn() -> None:
    """Also the part of it without a voice, and past the first minute."""
    long = turn(0, 200, voice={**VOICE, "voiced_share": 0.1}, loudness_db=-30.0)
    short = [turn(200 + i * 60, 260 + i * 60, loudness_db=-10.0) for i in range(3)]
    assert summarize(measured(long, *short)).loudness_db == -30.0


@pytest.mark.parametrize(
    "bad",
    [
        turn(voice={**VOICE, "jitter": float("nan")}),
        turn(pitch_hz=float("inf")),
        turn(voice={**VOICE, "voiced_share": 1.5}),
        turn(5, 5),
        turn(-1, 5),
    ],
    ids=["nan", "infinite", "share", "no time", "before the start"],
)
def test_a_measure_that_cannot_be_is_refused(bad: pb.TurnVoice) -> None:
    with pytest.raises(ValueError):
        read(turn(), bad)


def test_measures_of_before_the_engine_say_who_made_them() -> None:
    """Praat's were stored without a word about it, and are read as they are."""
    old = VoiceStats.model_validate({"f0_median_hz": 118.0, "voiced_fraction": 0.4})
    assert (old.source, old.rules_version, old.f0_median_hz) == ("praat", None, 118.0)
