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
