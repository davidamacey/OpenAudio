"""The engine's calls that make a new file, separation and noise removal: the request, the files as they
arrive, and a refusal in words.

The engine reads the recording from the media volume itself and resamples it; no audio of a request passes
through this app. It sends a file in pieces and its totals with the last one.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from uuid import UUID

from app.engine._gen import engine_pb2 as pb
from app.engine.errors import EngineBroken, EngineRefused
from app.engine.source import source_for
from app.schemas.recordings import CleanRequest, SeparateRequest

type FileMessage = pb.SeparateResponse | pb.DenoiseResponse

EXTENSION: Final = "flac"
_FIND_SPANS: Final = {
    "auto": pb.FIND_SPANS_AUTO,
    "on": pb.FIND_SPANS_ON,
    "off": pb.FIND_SPANS_OFF,
}


def separate_request(
    params: SeparateRequest,
    *,
    recording_id: UUID,
    key: str,
    duration_s: float | None,
    deadline_s: int,
) -> pb.SeparateRequest:
    request = pb.SeparateRequest(
        file_ref=str(recording_id),
        source=source_for(key),
        prompt=params.prompt,
        sound_spans=[pb.TimeSpan(start_s=s.start_s, end_s=s.end_s) for s in params.sound_spans],
        find_spans=_FIND_SPANS[params.find_spans],
        preset=params.preset,
        residual=params.keep_residual,
        seed=params.seed,
        audio_format=pb.AUDIO_EXPORT_FORMAT_FLAC,
        deadline_s=deadline_s,
        priority=pb.PRIORITY_BULK,
    )
    if params.start_s is not None or params.end_s is not None:
        end_s = params.end_s if params.end_s is not None else duration_s
        if end_s is None:
            raise ValueError("a range without an end needs the length of the recording")
        request.span.CopyFrom(pb.TimeSpan(start_s=params.start_s or 0.0, end_s=end_s))
    return request


def denoise_request(
    params: CleanRequest, *, recording_id: UUID, key: str, deadline_s: int
) -> pb.DenoiseRequest:
    return pb.DenoiseRequest(
        file_ref=str(recording_id),
        source=source_for(key),
        strength=params.strength,
        audio_format=pb.AUDIO_EXPORT_FORMAT_FLAC,
        deadline_s=deadline_s,
        priority=pb.PRIORITY_BULK,
    )


@dataclass(frozen=True)
class Produced:
    """A whole file of the engine, and what it says of how it was made."""

    path: Path
    model: pb.AnalysisModel
    seed: int | None = None  # the one used, also when the request named none
    preset: str = ""
    watermark: str = ""


@dataclass
class _Partial:
    path: Path
    size: int = 0
    digest: hashlib._Hash = field(default_factory=hashlib.sha256)


def receive(
    messages: Iterable[FileMessage],
    folder: Path,
    tick: Callable[[float], None],
    expected: frozenset[int] = frozenset({pb.AUDIO_PART_TARGET}),
) -> dict[int, Produced]:
    """Write each part to a file of its own as it arrives. A part counts once it is whole and matches the
    engine's checksum, and only all `expected` parts together are an answer; else no file is left."""
    partial: dict[int, _Partial] = {}
    done: dict[int, Produced] = {}
    try:
        for message in messages:
            if message.HasField("fraction"):  # a message with bytes has none, and 0 would jump back
                tick(message.fraction)
            if not message.data and not message.last:
                continue
            part = _part_of(message)
            if part not in expected or part in done:
                raise EngineBroken("the engine sent a file that was not asked for")
            into = partial.setdefault(part, _Partial(folder / f"part-{part}.partial"))
            with into.path.open("ab") as file:
                file.write(message.data)
            into.size += len(message.data)
            into.digest.update(message.data)
            if message.last:
                done[part] = _whole(into, message)
        if done.keys() != expected:
            raise EngineBroken("the engine ended before every file was complete")
    except BaseException:
        for path in [p.path for p in partial.values()] + [d.path for d in done.values()]:
            path.unlink(missing_ok=True)
        raise
    return done


def _part_of(message: FileMessage) -> int:
    return message.part if isinstance(message, pb.SeparateResponse) else pb.AUDIO_PART_TARGET


def _whole(partial: _Partial, last: FileMessage) -> Produced:
    if partial.size != last.bytes or partial.digest.hexdigest() != last.sha256:
        raise EngineBroken("the produced file does not match its checksum")
    if last.extension != EXTENSION:
        raise EngineBroken("the produced file is not FLAC")
    path = partial.path.rename(partial.path.with_suffix(f".{EXTENSION}"))
    if isinstance(last, pb.DenoiseResponse):
        return Produced(path, last.model)
    return Produced(path, last.model, last.seed, last.preset, last.watermark)


# --- refusals ---------------------------------------------------------------------------------------

# The engine has one reason for most of what is wrong with a request, and says which it is only in its
# text. That text is matched here to choose a sentence of ours and never shown; one it words differently
# gets the general sentence.
_BY_TEXT: Final[tuple[tuple[str, str], ...]] = (
    (
        "^the search for the sound's spans",
        "the sound could not be looked for by this description; word it differently, "
        "or mark the places yourself",
    ),
    ("the prompt has", "the description is too long for the model; use fewer words, in English"),
    ("prompt must hold", "describe the sound in English, in at most 200 characters"),
    ("span starts after", "the chosen range is outside the recording"),
    ("no sound span lies", "none of the marked places is in the chosen range"),
    ("shorter than", "this is too short to work on; choose a longer range"),
    ("states no length", "this file does not say how long it is; choose a range with an end"),
    ("holds no audio", "this recording has no audio"),
    ("at most \\d+ channels", "this recording has more channels than the engine takes"),
)
_SEARCH_LIMIT: Final = re.compile(
    r"longer than the (\d+) seconds in which a sound's spans are looked for"
)
_LIMIT: Final = re.compile(r"longer than the (\d+) seconds")


def refusal_in_words(exc: EngineRefused, *, finding_spans: bool = False) -> str:
    """Why the engine does not do it, for the user. `finding_spans`: it was told to look for the places of
    the sound itself, which only an engine with a model for that does."""
    if (most_searched := _SEARCH_LIMIT.search(exc.detail)) is not None:
        return (
            f"the engine looks for a sound in at most {_length(int(most_searched[1]))} at once; "
            "choose a shorter part, or mark the places yourself"
        )
    limit = _LIMIT.search(exc.detail)
    if exc.reason == "DURATION_LIMIT" or limit is not None:
        most = f"at most {_length(int(limit[1]))}" if limit is not None else "less"
        return f"this is too long to do at once: the engine takes {most}; choose a shorter part"
    if exc.status == "INVALID_ARGUMENT" and not exc.reason:
        for text, sentence in _BY_TEXT:
            if re.search(text, exc.detail):
                return sentence
    if exc.reason == "UNKNOWN_FEATURE":
        return "the engine does not offer this now"
    if finding_spans and exc.status == "FAILED_PRECONDITION" and not exc.reason:
        return (
            "the engine has no model that finds where a sound is; mark the places, or leave it out"
        )
    return exc.message


def _length(seconds: int) -> str:
    if seconds >= 7200 and seconds % 3600 == 0:
        return f"{seconds // 3600} hours"
    return f"{seconds // 60} minutes" if seconds >= 120 else f"{seconds} seconds"
