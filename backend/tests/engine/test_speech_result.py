"""What is kept of the speakers and the transcript, and the fields nothing keeps."""

from __future__ import annotations

import math
from typing import Any

import pytest

from app.engine import reasons
from app.engine._gen import engine_pb2 as pb
from app.engine.speech_result import (
    SPEECH_NOT_KEPT,
    Notice,
    done,
    notices,
    read_speakers,
    read_transcript,
    speech_spans,
)
from tests.engine.speech_samples import provenance, raw, spoken_result, voice

MESSAGES = {
    "JobResult",
    "Segment",
    "Word",
    "DiarizeRecord",
    "Overlap",
    "Centroid",
    "Provenance",
    "AssignedSegment",
    "AssignedWord",
}
FIELDS = sorted(
    f"{name}.{field.name}"
    for name in MESSAGES
    for field in pb.DESCRIPTOR.message_types_by_name[name].fields
)


def full() -> pb.JobResult:
    """Something in every field, also in those nobody keeps."""
    result = spoken_result(
        segments=raw(),
        audio_duration_s=12,
        analysis=pb.Analysis(slots=[pb.AnalysisSlotReport(slot="events")]),
        skipped_capabilities=[pb.CapabilitySkip(capability="gender")],
        stage_timings=pb.StageTimings(),
        provenance=provenance(
            asr_routing_reason="lid_recheck",
            kernel_tier="sm86",
            segmentation_math="fp32",
            embedding_math="fp32",
            embed_window_rule="native_length",
            word_timing="ctc",
            asr_task=pb.ASR_TASK_TRANSCRIBE,
            asr_warnings=["language_not_checked"],
            clock=1,
        ),
    )
    result.speaker_gender["SPEAKER_00"].SetInParent()
    result.waveform["small"].SetInParent()
    return result


def everything(result: pb.JobResult) -> list[Any]:
    out: list[Any] = [notices(result.provenance)]
    for slot in ("diarization", "transcription"):
        end = done(slot, result.provenance)
        assert end.model is not None
        out.append((end.slot, end.state, end.model.id, end.model.revision))
    out.append(read_speakers(result))
    out += [read_transcript(result, by_speaker=both) for both in (True, False)]
    return out


def clear(result: pb.JobResult, name: str) -> None:
    message, field = name.split(".")
    found: dict[str, list[Any]] = {
        "JobResult": [result],
        "Segment": list(result.segments),
        "Word": [w for s in result.segments for w in s.words],
        "DiarizeRecord": list(result.diarize_records),
        "Overlap": [result.overlap],
        "Centroid": list(result.centroids),
        "Provenance": [result.provenance],
        "AssignedSegment": list(result.assigned_segments),
        "AssignedWord": [w for s in result.assigned_segments for w in s.words],
    }
    assert found[message]
    assert any(f.name == field for m in found[message] for f, _ in m.ListFields()), "not filled"
    for each in found[message]:
        each.ClearField(field)


@pytest.mark.parametrize("name", FIELDS)
def test_every_field_of_the_speech_is_used_or_listed(name: str) -> None:
    before, cut = everything(full()), full()
    clear(cut, name)
    try:
        same = everything(cut) == before
    except ValueError:
        same = False
    assert same == (name in SPEECH_NOT_KEPT)


def test_the_list_names_only_fields_that_exist() -> None:
    assert set(SPEECH_NOT_KEPT) <= set(FIELDS) and all(SPEECH_NOT_KEPT.values())


def test_each_word_has_the_speaker_the_engine_named() -> None:
    transcript = read_transcript(spoken_result(), by_speaker=True).transcript
    assert transcript is not None
    said = [(w.word, w.speaker) for s in transcript.segments for w in s.words]
    assert said == [
        ("Hello", "SPEAKER_00"),
        ("there.", "SPEAKER_01"),
        ("Good", "SPEAKER_01"),
        ("day.", "SPEAKER_01"),
    ]
    assert [s.text for s in transcript.segments] == ["Hello there.", "Good day."]
    assert transcript.segments[0].words[0].confidence == 0.75


def test_a_transcript_without_speakers_names_nobody() -> None:
    found = read_transcript(
        spoken_result(assigned_segments=[], segments=raw(), language=""), by_speaker=False
    )
    assert found.transcript is not None and found.transcript.language is None
    assert {w.speaker for s in found.transcript.segments for w in s.words} == {None}
    assert found.said == "Transcribed 2 segments, 4 words with parakeet-tdt-0_6b-v3."


def test_a_speaker_without_a_voiceprint_is_there() -> None:
    found = read_speakers(spoken_result())
    assert found.speakers is not None
    assert {t.speaker for t in found.speakers.turns} == {"SPEAKER_00", "SPEAKER_01"}
    assert list(found.speakers.embeddings) == ["SPEAKER_00"]
    assert [(o.start_s, o.end_s) for o in found.speakers.overlaps] == [(5.75, 6.25)]
    assert "Found 2 speakers in 2 turns" in found.said and "1 said too little" in found.said


@pytest.mark.parametrize(
    "vector", [[1.0] * 128, [0.0] * 256, [*voice(0)[:255], math.nan]], ids=["short", "zero", "nan"]
)
def test_a_vector_that_is_no_voiceprint_is_refused(vector: list[float]) -> None:
    broken = spoken_result(centroids=[pb.Centroid(label="SPEAKER_00", vector=vector)])
    with pytest.raises(ValueError, match="voiceprint"):
        read_speakers(broken)


def test_speech_the_database_could_not_take_is_refused() -> None:
    backwards = [pb.DiarizeRecord(start_s=4, end_s=3, speaker="SPEAKER_00")]
    with pytest.raises(ValueError, match="speech from"):
        read_speakers(spoken_result(diarize_records=backwards))
    nul = [pb.AssignedSegment(text="a\0b", start_s=0, end_s=1)]
    with pytest.raises(ValueError, match="NUL"):
        read_transcript(spoken_result(assigned_segments=nul), by_speaker=True)


def test_a_segment_of_a_moment_costs_nothing() -> None:
    moment = [pb.AssignedSegment(text="Hm", start_s=2, end_s=2, speaker="SPEAKER_00")]
    found = read_transcript(spoken_result(assigned_segments=moment), by_speaker=True)
    assert found.transcript is not None
    [segment] = found.transcript.segments
    assert segment.start_s < segment.end_s < 2.1
    assert (segment.text, segment.words) == ("Hm", []), "without word times its text stays"


@pytest.mark.parametrize(
    ("model", "licence"),
    [
        ("parakeet-tdt-0_6b-v3@1", "CC-BY-4.0"),
        ("whisper-large-v3-turbo@1", "MIT"),
        ("whisper-large-v3@1", "Apache-2.0"),
        ("whisper-distil-large-v3@1", "MIT"),
        ("whisper-crisperwhisper@1", "CC-BY-NC-4.0"),
        ("another-model@1", "not stated"),
    ],
)
def test_the_licence_of_a_recogniser(model: str, licence: str) -> None:
    end = done("transcription", provenance(asr_model=model))
    assert end.model is not None and end.model.licence == licence


def test_the_revision_of_the_speaker_model_has_its_recipe() -> None:
    """The recipe changes the voiceprints as much as the weights do."""
    end = done("diarization", provenance())
    assert end.model is not None
    assert end.model.id == "avencera/speakrs-models"
    assert end.model.revision == "67f963b6a1d9+real-frame-cmn-l10m28"
    with pytest.raises(ValueError, match="without the model"):
        done("diarization", provenance(diarization_model=""))


@pytest.mark.parametrize(
    ("reason", "warnings", "found"),
    [
        ("auto_speed", [], []),
        ("user_choice", [], []),
        (
            "only_family_installed",
            ["language_not_checked"],
            [Notice("only_family_installed"), Notice("language_not_checked")],
        ),
        ("", ["language_forced:de"], [Notice("language_forced", "de")]),
        ("a_reason_of_next_year", [], [Notice("a_reason_of_next_year")]),
    ],
)
def test_what_the_recogniser_did_other_than_asked_is_a_notice(
    reason: str, warnings: list[str], found: list[Notice]
) -> None:
    assert notices(provenance(asr_routing_reason=reason, asr_warnings=warnings)) == found


def test_every_notice_of_the_engine_has_words() -> None:
    """Listed from the engine's `family.rs` and `alone.rs` by hand; the last two lines are this app's own."""
    known = (
        "auto_task_translate auto_language_not_supported auto_vocabulary lid_unsupported_language"
    )
    known += " lid_low_confidence lid_recheck parakeet_not_served only_family_installed"
    known += " language_not_checked vocabulary_not_applied language_forced"
    known += " speaker_count_not_used one_language_per_file speaker_not_heard speaker_split"
    known += " voices_without_speakers"
    assert set(reasons.NOTICES) == set(known.split())
    assert "engine says a_new_one (x)" in reasons.notice_in_words("a_new_one", "x")


def test_where_the_engine_found_speech() -> None:
    assert speech_spans(spoken_result()) == [(0, 6, None), (6, 12, None)]
    only_text = spoken_result(diarize_records=[], assigned_segments=[], segments=raw())
    assert speech_spans(only_text) == [(0.5, 1.4, None), (6.5, 7.5, None)]
