"""The engine request of an analysis: which slots, over which windows.

Emotion, language and the noise report speak of who talks when, so they get the recording's current
speaker turns; the other slots cover the whole recording in windows of their own.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from itertools import islice
from typing import Final
from uuid import UUID

from app.engine._gen import engine_pb2 as pb
from app.engine.source import source_for
from app.schemas.recordings import AnalyzeOptions

# The contract's most windows of one request (AnalysisOptions.windows).
MAX_WINDOWS: Final = 20_000
# A longer turn is asked in pieces: mood and language can change inside it.
TURN_MAX_S: Final = 30.0
# Below this a turn is an edge of speech detection. What is too short to judge is the engine's to say.
TURN_MIN_S: Final = 0.1
# Slots whose windows are turns, and what a turn's window names for them: the noise report takes the
# windows of `affect` as the speech, also when `affect` is not asked for.
TURN_SLOTS: Final[dict[str, str]] = {"affect": "affect", "language": "language", "noise": "affect"}


@dataclass(frozen=True)
class TurnWindow:
    """One piece of a speaker turn, under the id its results come back with."""

    id: str
    start_s: float
    end_s: float
    speaker_id: int | None


def turn_windows(turns: Sequence[tuple[float, float, int | None]]) -> list[TurnWindow]:
    """The turns as windows, in time order. Of more than the contract takes, the longest."""
    pieces: list[tuple[float, float, int | None]] = []
    for start, end, speaker_id in turns:
        while end - start >= TURN_MIN_S:
            # A rest too short to ask about stays with the piece before it.
            cut = start + TURN_MAX_S
            stop = end if end - cut < TURN_MIN_S else cut
            pieces.append((start, stop, speaker_id))
            start = stop
    if len(pieces) > MAX_WINDOWS:
        longest = sorted(pieces, key=lambda p: p[0] - p[1])
        pieces = sorted(islice(longest, MAX_WINDOWS), key=lambda p: (p[0], p[1]))
    return [TurnWindow(f"t{i}", a, b, spk) for i, (a, b, spk) in enumerate(pieces)]


def build_request(
    *,
    job_id: UUID,
    recording_id: UUID,
    key: str,
    duration_s: float | None,
    slots: Collection[str],
    windows: Sequence[TurnWindow],
    options: AnalyzeOptions,
    deadline_s: int,
) -> pb.SubmitRequest:
    """One job for every slot of `slots`. The same `job_id` finds the same job again, so a second
    delivery joins the work of the first."""
    analysis = pb.AnalysisOptions(noise="noise" in slots)
    for slot in slots:
        if slot != "noise":
            setattr(analysis, slot, "auto")
    if "events" in slots:
        analysis.event_threshold = options.event_threshold
        analysis.scores = pb.ANALYSIS_SCORES_ALL
    # Named on every window: one that names no slot is for all of them, embeddings and quality too.
    names = sorted({TURN_SLOTS[slot] for slot in slots if slot in TURN_SLOTS})
    if names:
        speakers = _speaker_names(windows)
        analysis.windows.extend(
            pb.AnalysisWindow(
                id=w.id,
                start_s=w.start_s,
                end_s=w.end_s,
                speaker=speakers.get(w.speaker_id, ""),
                slots=names,
            )
            for w in windows
        )
    return pb.SubmitRequest(
        job_id=str(job_id),
        file_ref=str(recording_id),
        source=source_for(key),
        declared_duration_s=duration_s,
        # EXTERNAL without a transcript: a job that recognises nothing.
        asr=pb.AsrOptions(family=pb.ASR_FAMILY_EXTERNAL),
        priority=pb.PRIORITY_BULK,
        deadline_s=deadline_s,
        analysis=analysis,
    )


def _speaker_names(windows: Sequence[TurnWindow]) -> dict[int | None, str]:
    """A name per speaker inside this request; the database's own numbers stay here."""
    ids = dict.fromkeys(w.speaker_id for w in windows if w.speaker_id is not None)
    return {speaker_id: f"speaker-{n}" for n, speaker_id in enumerate(ids, 1)}
