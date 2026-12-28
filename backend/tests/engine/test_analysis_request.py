"""What the engine is asked: one job for all slots, and turns only for the slots that speak of turns."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.engine import analysis_request
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_request import build_request, turn_windows
from app.engine.contract import needed_features
from app.schemas.recordings import AnalyzeOptions

JOB = UUID("11111111-1111-4111-8111-111111111111")
RECORDING = UUID("22222222-2222-4222-8222-222222222222")
TURNS = [(0.0, 4.0, 71), (4.0, 9.0, None), (9.0, 12.0, 72)]


def ask(
    slots: list[str],
    turns: Any = TURNS,
    duration_s: float | None = 12.0,
    offered: tuple[str, ...] = (),
    **options: Any,
) -> pb.SubmitRequest:
    return build_request(
        job_id=JOB,
        recording_id=RECORDING,
        key="recordings/r/original.mp3",
        duration_s=duration_s,
        slots=slots,
        windows=turn_windows(turns),
        options=AnalyzeOptions(**options),
        deadline_s=600,
        offered=offered,
    )


def test_one_request_asks_for_every_slot() -> None:
    request = ask(["events", "affect", "language", "noise"], event_threshold=0.45)
    assert needed_features(request) == {
        "jobs.analysis.events",
        "jobs.analysis.affect",
        "jobs.analysis.language",
        "jobs.analysis.noise",
    }
    assert request.analysis.event_threshold == 0.45
    assert request.analysis.scores == pb.ANALYSIS_SCORES_ALL
    assert (request.job_id, request.file_ref) == (str(JOB), str(RECORDING))
    assert request.source.scratch_path.endswith("/media/recordings/r/original.mp3")
    assert request.priority == pb.PRIORITY_BULK and request.declared_duration_s == 12.0


def test_a_threshold_is_sent_only_when_somebody_chose_one() -> None:
    """Sent, one number would replace every threshold the engine has measured for a sound."""
    assert not ask(["events"]).analysis.HasField("event_threshold")
    for chosen in (0.0, 0.3):
        analysis = ask(["events"], event_threshold=chosen).analysis
        assert analysis.HasField("event_threshold") and analysis.event_threshold == chosen


def test_the_result_is_held_until_it_is_stored_by_an_engine_that_can() -> None:
    assert not ask(["events"]).hold_until_collected, "an older engine would refuse the job"
    request = ask(["events"], offered=("jobs.collect",))
    assert request.hold_until_collected
    assert needed_features(request) == {"jobs.analysis.events", "jobs.collect"}


@pytest.mark.parametrize(
    ("slots", "named"),
    [
        (["events", "affect", "language", "noise", "delivery"], ["affect", "language"]),
        (["language", "events"], ["language"]),
        # The noise report takes the windows of `affect` as the speech.
        (["noise"], ["affect"]),
    ],
)
def test_embeddings_are_not_per_turn(slots: list[str], named: list[str]) -> None:
    """A window that names no slot is for all of them: one vector per turn, and quality per turn."""
    windows = ask(slots).analysis.windows
    assert len(windows) == 3
    assert [list(w.slots) for w in windows] == [named] * 3


def test_the_voice_is_measured_on_the_turns() -> None:
    """The contract refuses a report without the delivery, and measures on the windows of `affect`."""
    request = ask(["delivery"])
    assert request.analysis.delivery and request.analysis.voice_report
    assert [list(w.slots) for w in request.analysis.windows] == [["affect"]] * 3
    assert needed_features(request) == {"jobs.analysis.delivery"}
    others = ask(["events", "affect", "noise"]).analysis
    assert not others.delivery and not others.voice_report


def test_the_quality_is_of_the_whole_recording() -> None:
    """With windows for it the engine would score each and not the recording."""
    alone = ask(["quality"])
    assert needed_features(alone) == {"jobs.analysis.quality"}
    assert alone.analysis.quality == "auto" and not alone.analysis.windows
    beside = ask(["quality", "affect"]).analysis.windows
    assert [list(w.slots) for w in beside] == [["affect"]] * 3


def test_events_alone_send_no_turns() -> None:
    assert not ask(["events"]).analysis.windows


def test_speakers_have_names_of_this_request_only() -> None:
    """The database's numbers (71, 72) stay here."""
    speakers = [w.speaker for w in ask(["affect"]).analysis.windows]
    assert speakers == ["speaker-1", "", "speaker-2"]


def test_a_long_turn_is_asked_in_pieces_without_a_scrap_at_its_end() -> None:
    windows = turn_windows([(10.0, 85.0, 5), (90.0, 150.05, 6), (200.0, 200.05, 6)])
    assert [(w.start_s, w.end_s, w.speaker_id) for w in windows] == [
        (10.0, 40.0, 5),
        (40.0, 70.0, 5),
        (70.0, 85.0, 5),
        (90.0, 120.0, 6),
        (120.0, 150.05, 6),
    ]


def test_of_too_many_turns_the_longest_are_asked_in_time_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(analysis_request, "MAX_WINDOWS", 2)
    windows = turn_windows([(0.0, 5.0, 1), (6.0, 7.0, 1), (8.0, 15.0, 1)])
    assert [(w.id, w.start_s) for w in windows] == [("t0", 0.0), ("t1", 8.0)]


@pytest.mark.parametrize(
    ("duration_s", "scores", "top_k"),
    [
        # `analysis.max_scores_mb` is 16: 16 * 2**20 bytes / (527 labels * 4 bytes) = 7958.8 windows of
        # a second each.
        (7958.0, pb.ANALYSIS_SCORES_ALL, 0),
        (7958.1, pb.ANALYSIS_SCORES_TOP, 20),
        (4 * 3600.0, pb.ANALYSIS_SCORES_TOP, 20),
        (None, pb.ANALYSIS_SCORES_TOP, 20),
    ],
)
def test_of_a_long_recording_the_highest_scores_are_asked_for(
    duration_s: float | None, scores: int, top_k: int
) -> None:
    analysis = ask(["events"], duration_s=duration_s).analysis
    assert (analysis.scores, analysis.top_k) == (scores, top_k)
