"""The engine request of an analysis: speakers and transcript, and which slots over which windows.

Emotion, language, the voice measures and the noise report speak of who talks when. In a job that finds the speakers itself
they use those turns; otherwise they get the recording's current ones. The other slots cover the whole
recording in windows of their own.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from itertools import islice
from math import ceil
from typing import Final
from uuid import UUID

from app.core.config import get_settings
from app.engine._gen import engine_pb2 as pb
from app.engine.capability import COLLECT, SPEECH
from app.engine.source import source_for
from app.schemas.recordings import AnalyzeOptions

# The contract's most windows of one request (AnalysisOptions.windows).
MAX_WINDOWS: Final = 20_000
# A longer turn is asked in pieces: mood and language can change inside it.
TURN_MAX_S: Final = 30.0
# Below this a turn is an edge of speech detection. What is too short to judge is the engine's to say.
TURN_MIN_S: Final = 0.1
# Slots whose windows are turns, and what a turn's window names for them: the noise report and the
# voice measures take the windows of `affect` as the speech, also when `affect` is not asked for.
TURN_SLOTS: Final[dict[str, str]] = {
    "affect": "affect",
    "language": "language",
    "noise": "affect",
    "delivery": "affect",
}
# Slots without a model: they are asked for with yes, not with a name.
_MEASURES: Final = frozenset({"noise", "delivery"})

# The engine sends no score table above this (its `analysis.max_scores_mb`, which this is the default
# of), and no contract field tells it or the shape of a table beforehand. So the size is worked out for
# the largest table of an events model: AudioSet's labels, a window a second, as FP32.
MAX_TABLE_BYTES: Final = 16 * 1024 * 1024
EVENT_LABELS: Final = 527
EVENT_HOP_S: Final = 1.0
SCORE_BYTES: Final = 4
# The labels kept of each window when all of them would not fit.
TOP_K: Final = 20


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
    offered: Collection[str] = (),
) -> pb.SubmitRequest:
    """One job for every part of `slots`, the speech among them. The same `job_id` finds the same job
    again, so a second delivery joins the work of the first. `offered`: the engine's features, for a wish
    an older engine need not know."""
    request = pb.SubmitRequest(
        job_id=str(job_id),
        file_ref=str(recording_id),
        source=source_for(key),
        declared_duration_s=duration_s,
        priority=pb.PRIORITY_BULK,
        deadline_s=deadline_s,
        hold_until_collected=COLLECT in offered,
    )
    _ask_for_speech(request, slots, options, offered)
    if analysis_slots := [slot for slot in slots if slot not in SPEECH]:
        request.analysis.CopyFrom(_analysis(analysis_slots, windows, options, duration_s))
    return request


def _ask_for_speech(
    request: pb.SubmitRequest,
    slots: Collection[str],
    options: AnalyzeOptions,
    offered: Collection[str],
) -> None:
    speakers = "diarization" in slots
    if speakers:
        request.diarization.enabled = True
        request.diarization.return_centroids = True
        request.diarization.detect_overlap = True
    if "transcription" not in slots:
        # EXTERNAL without a transcript: a job that recognises nothing.
        request.asr.family = pb.ASR_FAMILY_EXTERNAL
        return
    request.asr.CopyFrom(
        pb.AsrOptions(
            # The engine chooses the recogniser that knows the language, and says why it did.
            family=pb.ASR_FAMILY_AUTO,
            on_unsupported=pb.ON_UNSUPPORTED_REROUTE,
            language=options.language or "",
            task=pb.ASR_TASK_TRANSCRIBE,
            vad=pb.Vad(enabled=True, onset=options.vad_threshold),
            word_timestamps=True,
            # It says which model the card keeps, and a shared engine refuses that from us.
            deployment_choice="jobs.asr.deployment_choice" in offered
            and not get_settings().engine_shared,
        )
    )
    # Without speakers an assigned transcript would call everybody SPEAKER_00.
    request.assembly.mode = pb.ASSEMBLY_MODE_ASSIGNED if speakers else pb.ASSEMBLY_MODE_RAW


def _analysis(
    slots: Collection[str],
    windows: Sequence[TurnWindow],
    options: AnalyzeOptions,
    duration_s: float | None,
) -> pb.AnalysisOptions:
    # Pitch alone is in the delivery; jitter, shimmer and formants are in the report.
    analysis = pb.AnalysisOptions(voice_report="delivery" in slots)
    for slot in slots:
        setattr(analysis, slot, True if slot in _MEASURES else "auto")
    if "events" in slots:
        # Any number here takes the place of all the engine measured, one for each sound.
        if options.event_threshold is not None:
            analysis.event_threshold = options.event_threshold
        if _all_scores_fit(duration_s):
            analysis.scores = pb.ANALYSIS_SCORES_ALL
        else:
            analysis.scores, analysis.top_k = pb.ANALYSIS_SCORES_TOP, TOP_K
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
    return analysis


def _all_scores_fit(duration_s: float | None) -> bool:
    """Whether the score of every label fits in one table; not when the length is unknown."""
    if duration_s is None:
        return False
    return ceil(duration_s / EVENT_HOP_S) * EVENT_LABELS * SCORE_BYTES <= MAX_TABLE_BYTES


def _speaker_names(windows: Sequence[TurnWindow]) -> dict[int | None, str]:
    """A name per speaker inside this request; the database's own numbers stay here."""
    ids = dict.fromkeys(w.speaker_id for w in windows if w.speaker_id is not None)
    return {speaker_id: f"speaker-{n}" for n, speaker_id in enumerate(ids, 1)}
