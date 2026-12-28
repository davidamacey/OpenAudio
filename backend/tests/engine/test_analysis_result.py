"""The engine's answer as rows. The check on the fields walks the contract, so a field that is new there,
or that a reader stops using, fails here."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from google.protobuf.descriptor import Descriptor
from google.protobuf.message import Message

from app.db.enums import Layer
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_request import TurnWindow
from app.engine.analysis_result import MALFORMED, NOT_KEPT, read_slot, score_declaration, slot_ends
from tests.engine.analysis_samples import MODEL, event_table, report, scores

RATED = {"enjoyment": 6.5, "usefulness": 5.25, "complexity": 2.5, "production_quality": 7.75}
WINDOWS = [TurnWindow("t0", 0.0, 6.0, 71), TurnWindow("t1", 6.0, 12.0, 72)]


def full() -> pb.Analysis:
    """An answer with something in every field the readers use, and in those nobody keeps."""
    lost = pb.FailedWindow(id="t1", start_s=6, end_s=12, reason="internal")
    how = {"windows": 9, "windows_failed": 1, "seconds": 2.5, "message": "text"}
    slots = [
        report(
            slot,
            "PARTIAL",
            "deadline",
            **how,
            failed_windows=[lost],
            windows_silent=1,
            silent_windows=[pb.AnalysisWindow(id="t0", start_s=0, end_s=6)],
            band_limited=True,
            transfer=pb.Transfer(h2d_bytes=1),
            model=pb.AnalysisModel(**MODEL),
        )
        for slot in ("events", "affect", "language", "noise", "delivery", "quality")
    ]
    table = event_table(events="WINDOW_RULE")
    table.window_rule.gap_steps, table.window_rule.offset_ms = 2, 40
    table.label_index = b"\1\0"
    sound = pb.SoundEvent(label="Dog", start_s=1.5, end_s=2.5, score=0.75, speaker="s")
    turns = [
        pb.TurnVoice(
            id="t1",
            start_s=6,
            end_s=12,
            speaker="speaker-2",
            affect=scores(happy=0.7, sad=0.2, valence=0.9),
            delivery=pb.Delivery(
                words_per_minute=150,
                pause_s=1,
                pitch_hz=200,
                pitch_spread_st=4,
                loudness_db=-20,
                loudness_delta_db=1,
            ),
            voice=pb.VoiceReport(
                pitch_min_hz=150,
                pitch_max_hz=300,
                voiced_share=0.5,
                jitter=0.01,
                shimmer=0.05,
                hnr_db=12,
                f1_hz=500,
                f2_hz=1500,
                f3_hz=2500,
            ),
            speech_over_noise_db=20,
        ),
        pb.TurnVoice(id="t0", end_s=6, affect_unscored=pb.AFFECT_UNSCORED_TOO_SHORT),
    ]
    return pb.Analysis(
        slots=slots,
        events=[sound],
        turns=turns,
        quality=[pb.QualityWindow(id="q", start_s=1, end_s=9, scores=scores(**RATED))],
        languages=[pb.LanguageWindow(id="t0", start_s=1, end_s=5.5, languages=scores(en=0.9))],
        scores=[table],
        embeddings=[pb.EmbeddingTable(slot="audio_embed")],
        sound_spans=[sound],
        noise=pb.NoiseReport(
            background_db=-52,
            speech_over_noise_db=21,
            pauses_muted=True,
            windows=[pb.NoiseWindow(start_s=1)],
        ),
        loud_sounds=[
            pb.SoundEvent(
                label="loud_sound", start_s=3.5, end_s=4.5, loudness_db=-12, over_background_db=40
            )
        ],
    )


def everything(analysis: pb.Analysis) -> list[Any]:
    """All that is kept of an answer: the rows and params, the score table, and the model's row."""
    out: list[Any] = []
    for slot, end in slot_ends(analysis).items():
        model = end.model
        known = model and (model.id, model.revision, model.licence, model.licence_use)
        out.append((slot, end.state, end.reason, known))
        if end.has_result:
            found = read_slot(end, analysis, WINDOWS)
            table = found.scores
            kept = table and (
                list(table.labels),
                list(table.start_s),
                table.window_s,
                table.encoding,
                table.values,
                table.label_index,
                score_declaration(table),
            )
            out.append((found.said, found.rows, found.params, kept, found.voices, found.quality))
    return out


# Messages of fields that are not kept, and the one that is only a number of the engine's work.
LEFT = {"Transfer", "FailedWindow", "NoiseWindow"}
LEFT |= {"EmbeddingTable", "AnalysisWindow"}


def fields_of(message: Descriptor, seen: set[str]) -> Iterator[tuple[str, str]]:
    if message.name in LEFT or message.name in seen:
        return
    seen.add(message.name)
    for f in message.fields:
        yield message.name, f.name
        if f.message_type is not None:
            yield from fields_of(f.message_type, seen)


FIELDS = sorted(fields_of(pb.Analysis.DESCRIPTOR, set()))


def messages(message: Message) -> Iterator[Message]:
    yield message
    for f, value in message.ListFields():
        if f.message_type is not None:
            for inner in value if f.is_repeated else [value]:
                yield from messages(inner)


@pytest.mark.parametrize(("message", "name"), FIELDS, ids=lambda v: str(v))
def test_every_field_of_analysis_is_used_or_listed(message: str, name: str) -> None:
    """Without a field that is kept, something of what we store is different; without one that is
    listed in NOT_KEPT, nothing is."""
    before, cut = everything(full()), full()
    filled = [m for m in messages(cut) if m.DESCRIPTOR.name == message]
    assert any(f.name == name for m in filled for f, _ in m.ListFields()), "the sample lacks it"
    for m in filled:
        m.ClearField(name)
    try:
        same = everything(cut) == before
    except (KeyError, ValueError):  # a slot without its name, or a row without its end
        same = False
    assert same == (f"{message}.{name}" in NOT_KEPT)


def test_the_list_names_only_fields_that_exist() -> None:
    assert set(NOT_KEPT) <= {f"{m}.{f}" for m, f in FIELDS}
    assert all(NOT_KEPT.values())


def read(slot: str, analysis: pb.Analysis) -> Any:
    analysis.slots.append(report(slot))
    return read_slot(slot_ends(analysis)[slot], analysis, WINDOWS)


def test_an_emotion_is_an_emotion_and_all_scores_are_kept() -> None:
    """Valence is a scale: the highest number of the turn, and no mood."""
    turn = pb.TurnVoice(id="t1", start_s=6, end_s=12, affect=scores(sad=0.6, happy=0.3, valence=9))
    [row] = read("affect", pb.Analysis(turns=[turn])).rows
    assert row["label"] == "sad" and row["confidence"] == 0.6 and row["layer"] == Layer.emotion
    assert (row["start_s"], row["end_s"]) == (6.0, 12.0)
    assert "speaker_id" not in row, "who speaks is worked out when the rows are written"
    assert row["attrs"] == {"scores": {"sad": 0.6, "happy": 0.3, "valence": 9.0}}


def test_a_turn_without_scores_gets_no_row_and_is_counted() -> None:
    turn = pb.TurnVoice(id="t0", start_s=0, affect_unscored=pb.AFFECT_UNSCORED_NEVER_ALONE)
    found = read("affect", pb.Analysis(turns=[turn]))
    assert found.rows == [] and found.params["unscored"] == 1 and "1 had too little" in found.said


def test_a_calm_turn_gets_no_emotion_and_keeps_its_scores() -> None:
    """The model has no class for a calm voice, so the highest of three low scores names nothing."""
    calm = pb.TurnVoice(
        id="t1", start_s=6, end_s=12, affect=scores(angry=0.12, happy=0.31, sad=0.14)
    )
    [row] = read("affect", pb.Analysis(turns=[calm])).rows
    assert row["label"] is None and row["confidence"] is None and row["layer"] == Layer.emotion
    assert row["attrs"] == {"scores": pytest.approx({"angry": 0.12, "happy": 0.31, "sad": 0.14})}


@pytest.mark.parametrize(
    ("given", "label"),
    [
        ({"angry": 0.1, "sad": 0.5}, "sad"),  # the threshold itself is an emotion
        ({"angry": 0.1, "sad": 0.499}, None),
        ({"arousal": 0.9, "sad": 0.4}, None),  # a scale names nothing, however high
        ({"sad": 0.75, "angry": 0.75}, "angry"),
        ({"angry": 0.75, "sad": 0.75}, "angry"),
    ],
)
def test_an_emotion_needs_the_models_own_threshold(
    given: dict[str, float], label: str | None
) -> None:
    turn = pb.TurnVoice(id="t1", start_s=6, end_s=12, affect=scores(**given))
    [row] = read("affect", pb.Analysis(turns=[turn])).rows
    assert row["label"] == label


def test_the_summary_counts_every_turn_once() -> None:
    turns = [
        pb.TurnVoice(id="a", start_s=0, end_s=2, affect=scores(sad=0.8)),
        pb.TurnVoice(id="b", start_s=2, end_s=4, affect=scores(sad=0.2)),
        pb.TurnVoice(id="c", start_s=4, end_s=6, affect=scores(happy=0.3)),
        pb.TurnVoice(id="d", start_s=6, end_s=7, affect_unscored=pb.AFFECT_UNSCORED_TOO_SHORT),
    ]
    found = read("affect", pb.Analysis(turns=turns))
    assert found.said == (
        "Classified emotion in 1 segments; 2 showed no clear emotion; "
        "1 had too little clear speech to judge."
    )
    assert found.params["unclear"] == 2 and found.params["unscored"] == 1


def test_an_answer_for_other_turns_keeps_its_own_times() -> None:
    """A joined job was asked with the turns of its first request: `t1` is another one now, and `t7` is
    none of them. The scores belong to the seconds the engine names."""
    turns = [
        pb.TurnVoice(id=name, start_s=start, end_s=end, affect=scores(sad=0.6))
        for name, start, end in (("t1", 5, 9), ("t7", 9, 11))
    ]
    rows = read("affect", pb.Analysis(turns=turns)).rows
    assert [(r["start_s"], r["end_s"]) for r in rows] == [(5.0, 9.0), (9.0, 11.0)]


def test_the_languages_of_the_windows_become_the_spans_that_route_transcription() -> None:
    languages = [
        pb.LanguageWindow(start_s=0, end_s=6, languages=scores(en=0.95, de=0.05)),
        pb.LanguageWindow(start_s=6, end_s=12, languages=scores(de=0.97, en=0.03)),
    ]
    rows = read("language", pb.Analysis(languages=languages)).rows
    assert [(r["label"], r["start_s"], r["end_s"]) for r in rows] == [
        ("en", 0.0, 6.0),
        ("de", 6.0, 12.0),
    ]
    assert rows[0]["attrs"]["scores"]["en"] == pytest.approx(0.95)


def test_a_loud_sound_with_a_name_is_not_a_second_row() -> None:
    loud = [
        pb.SoundEvent(label=label, start_s=1, end_s=2, loudness_db=-9, over_background_db=30)
        for label in ("Dog", "loud_sound")
    ]
    [row] = read("noise", pb.Analysis(loud_sounds=loud)).rows
    assert row["label"] == "Loud sound" and row["confidence"] is None
    assert row["attrs"] == {"loudness_db": -9.0, "over_background_db": 30.0}


def test_a_level_that_was_not_measured_is_left_out() -> None:
    assert read("noise", pb.Analysis(noise=pb.NoiseReport())).params["noise"] == {
        "pauses_muted": False
    }


def test_the_four_scores_are_kept_as_they_are() -> None:
    """The engine's own numbers, above 10 too: no scale is applied."""
    rated = {**RATED, "production_quality": 10.25}
    whole = pb.QualityWindow(end_s=12, scores=scores(**rated))
    found = read("quality", pb.Analysis(quality=[whole]))
    assert found.quality == rated and found.rows == [] and found.count == 4
    assert found.said == (
        "Sound quality, about 1 to 10 each: enjoyment 6.5, usefulness 5.2, complexity 2.5, "
        "production quality 10.2."
    )


NAN = float("nan")


@pytest.mark.parametrize(
    "windows",
    [
        [],
        [RATED, RATED],  # of windows nobody named
        [{**RATED, "complexity": NAN}],
        [{k: v for k, v in RATED.items() if k != "usefulness"}],
        [{**RATED, "loudness": 3.0}],
    ],
    ids=("none", "two", "no number", "three scores", "a fifth"),
)
def test_an_answer_that_is_not_four_scores_of_the_recording(
    windows: list[dict[str, float]],
) -> None:
    rated = [pb.QualityWindow(end_s=12, scores=scores(**w)) for w in windows]
    with pytest.raises(ValueError):
        read("quality", pb.Analysis(quality=rated))


@pytest.mark.parametrize(
    "event",
    [
        {"start_s": 2, "end_s": 2},
        {"start_s": 3, "end_s": 2},
        {"start_s": -1, "end_s": 2},
        {"start_s": 1, "end_s": float("inf")},
        {"start_s": NAN, "end_s": 2},
        {"start_s": 1, "end_s": 2, "label": "D\0g"},
    ],
    ids=str,
)
def test_a_row_the_database_refuses_is_found_before(event: dict[str, Any]) -> None:
    good = pb.SoundEvent(label="Dog", start_s=1, end_s=2, score=0.5)
    bad = pb.SoundEvent(**{"label": "Dog", "score": 0.5, **event})
    assert len(read("events", pb.Analysis(events=[good])).rows) == 1
    with pytest.raises(ValueError):
        read("events", pb.Analysis(events=[good, bad]))


def test_a_number_json_cannot_hold_is_found_before() -> None:
    turn = pb.TurnVoice(id="t1", start_s=6, end_s=12, affect=scores(sad=0.6, valence=NAN))
    with pytest.raises(ValueError):
        read("affect", pb.Analysis(turns=[turn]))
    with pytest.raises(ValueError):
        read("noise", pb.Analysis(noise=pb.NoiseReport(background_db=NAN)))


def test_a_result_names_its_model() -> None:
    end = slot_ends(pb.Analysis(slots=[report("events", model=None)]))["events"]
    with pytest.raises(ValueError, match="model"):
        read_slot(end, pb.Analysis(), WINDOWS)


@pytest.mark.parametrize(
    ("state", "reason", "stored"),
    [
        # The contract gives a reason exactly when a slot is not DONE; the table insists on it.
        (pb.ANALYSIS_SLOT_STATE_DONE, "busy", ("done", None)),
        (pb.ANALYSIS_SLOT_STATE_SKIPPED, "", ("skipped", "internal")),
        (pb.ANALYSIS_SLOT_STATE_FAILED, "Not A Code", ("failed", "internal")),
        (pb.ANALYSIS_SLOT_STATE_SKIPPED, "a_newer_code", ("skipped", "a_newer_code")),
        (pb.ANALYSIS_SLOT_STATE_UNSPECIFIED, "", ("failed", MALFORMED)),
        (99, "busy", ("failed", MALFORMED)),
    ],
)
def test_how_a_slot_ended_can_always_be_stored(
    state: Any, reason: str, stored: tuple[str, str | None]
) -> None:
    analysis = pb.Analysis(slots=[pb.AnalysisSlotReport(slot="events", state=state, reason=reason)])
    end = slot_ends(analysis)["events"]
    assert (end.state, end.reason) == stored
