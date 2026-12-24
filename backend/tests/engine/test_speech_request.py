"""What the engine is asked for speakers and a transcript, in the job of the other steps."""

from __future__ import annotations

from typing import Any

import pytest

from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_request import build_request
from app.engine.contract import needed_features
from app.schemas.recordings import AnalyzeOptions
from tests.engine.test_analysis_request import JOB, RECORDING, ask


def test_speakers_transcript_and_slots_are_one_request() -> None:
    request = ask(["diarization", "transcription", "events", "affect"], turns=[], language="de")
    assert needed_features(request) == {
        "jobs.asr",
        "jobs.diarize",
        "jobs.assembly",
        "jobs.assembly.assigned",
        "jobs.analysis.events",
        "jobs.analysis.affect",
    }
    assert request.asr.language == "de" and request.asr.word_timestamps
    assert request.assembly.mode == pb.ASSEMBLY_MODE_ASSIGNED
    asked = request.diarization
    assert asked.enabled and asked.return_centroids and asked.detect_overlap
    assert not asked.request_gender
    assert not request.analysis.windows, "the engine uses the turns it finds"


def test_the_engine_chooses_the_recogniser_and_never_a_model_of_ours() -> None:
    """A model the engine lacks would be refused; none is named, and a language Parakeet does not know
    goes to Whisper."""
    asr = ask(["transcription"], turns=[]).asr
    assert (asr.family, asr.on_unsupported) == (pb.ASR_FAMILY_AUTO, pb.ON_UNSUPPORTED_REROUTE)
    assert (asr.model, asr.whisper_model, asr.language) == ("", "", "")
    assert asr.task == pb.ASR_TASK_TRANSCRIBE


def test_a_transcript_alone_asks_for_no_speakers() -> None:
    """Assigned without speakers, every word would be SPEAKER_00's."""
    request = ask(["transcription"], turns=[])
    assert request.assembly.mode == pb.ASSEMBLY_MODE_RAW
    assert not request.HasField("diarization") and not request.HasField("analysis")


def test_speakers_alone_recognise_nothing() -> None:
    request = ask(["diarization"], turns=[])
    assert request.asr.family == pb.ASR_FAMILY_EXTERNAL and not request.HasField("assembly")


@pytest.mark.parametrize("threshold", [0.05, 0.5, 0.8])
def test_the_speech_threshold_passes_through(threshold: float) -> None:
    vad = ask(["transcription"], turns=[], vad_threshold=threshold).asr.vad
    assert vad.enabled and vad.onset == threshold
    assert not vad.HasField("offset"), "the engine refuses one"


@pytest.mark.parametrize(("offered", "said"), [([], False), (["jobs.asr.deployment_choice"], True)])
def test_the_chosen_model_stays_loaded_where_the_engine_knows_how(
    offered: list[str], said: bool
) -> None:
    values: dict[str, Any] = {"windows": [], "options": AnalyzeOptions(), "deadline_s": 60}
    request = build_request(
        job_id=JOB,
        recording_id=RECORDING,
        key="recordings/r/original.mp3",
        duration_s=12.0,
        slots=["transcription"],
        offered=offered,
        **values,
    )
    assert request.asr.deployment_choice is said
