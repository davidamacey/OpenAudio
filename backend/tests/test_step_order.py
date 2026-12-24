import pytest

from app.jobs.params import ENGINE_STEPS, AnalysisStep, ordered_steps


@pytest.mark.parametrize(
    ("asked", "runs"),
    [
        (["emotion"], ["vad", "emotion"]),
        (["emotion", "diarization"], ["diarization", "emotion"]),
        (["emotion", "vad"], ["vad", "emotion"]),
        (["events", "diarization"], ["diarization", "events"]),
    ],
)
def test_steps_run_in_order_with_their_dependencies(
    asked: list[AnalysisStep], runs: list[AnalysisStep]
) -> None:
    assert ordered_steps(asked) == runs


@pytest.mark.parametrize(
    ("asked", "detect", "runs"),
    [
        (["voice"], False, ["vad", "voice"]),
        (["voice", "diarization"], False, ["diarization", "voice"]),
        (["quality", "embed"], False, ["vad", "quality", "embed"]),
        (["transcription"], True, ["vad", "language", "transcription"]),
        (["transcription"], False, ["transcription"]),
        (["caption", "events", "fingerprint"], False, ["events", "fingerprint", "caption"]),
    ],
)
def test_understanding_steps_add_what_they_read(
    asked: list[AnalysisStep], detect: bool, runs: list[AnalysisStep]
) -> None:
    assert ordered_steps(asked, detect_language=detect) == runs


@pytest.mark.parametrize(
    ("asked", "runs"),
    [
        (["transcription", "emotion"], ["transcription", "emotion"]),
        (["emotion"], ["vad", "emotion"]),
        # Not the engine's: it reads the stored speech.
        (["transcription", "quality"], ["vad", "transcription", "quality"]),
    ],
)
def test_a_transcript_of_the_engine_finds_the_speech_for_its_own_job(
    asked: list[AnalysisStep], runs: list[AnalysisStep]
) -> None:
    assert ordered_steps(asked, on_engine=ENGINE_STEPS) == runs
