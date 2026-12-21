import pytest

from app.jobs.params import AnalysisStep, ordered_steps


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
        (["synthetic", "diarization"], False, ["diarization", "synthetic"]),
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
