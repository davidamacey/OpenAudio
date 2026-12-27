"""What the engine says of each part of a job it does not serve now (`CapacityResponse.capabilities`)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from app.engine._gen import engine_pb2 as pb

# The parts of a job that are no analysis slot, and the feature each needs.
SPEECH: Final[Mapping[str, str]] = {"diarization": "jobs.diarize", "transcription": "jobs.asr"}
# Slot -> the capability that is its switch, by the engine's names. The contract has no field for this.
ANALYSIS: Final[Mapping[str, str]] = {
    "diarization": "speakers",
    "transcription": "transcription",
    "events": "events",
    "affect": "emotion",
    "language": "spoken_language",
    "noise": "noise_level",
    "delivery": "delivery",
    "quality": "quality",
}
# The jobs that make a new file -> the capability that is its switch, and the feature of the call.
SOUND: Final[Mapping[str, tuple[str, str]]] = {
    "enhance": ("noise_removal", "media.denoise"),
    "separation": ("separation", "media.separate"),
}
# What finds the places of a described sound, which a separation uses when it looks for them itself. It has
# no feature of its own there: `jobs.analysis.sound_spans` is a job's.
SPAN_FINDER: Final = "sound_spans"
# The engine keeps a result until this app says that it is stored (`EngineClient.collect`).
COLLECT: Final = "jobs.collect"
# What the engine has a switch for and this app does not ask for.
NOT_USED: Final[Mapping[str, str]] = {
    "gender": "nothing here guesses the gender of a speaker",
    "pii": "nothing here looks for personal data in a transcript",
    "toxicity": "nothing here rates what is said",
    "search_text": "transcripts are found by their words, not by a text model",
    "chat_rerank": "questions are answered without ranking passages",
    "word_align": "word times are taken as the transcription gives them",
    "live_streaming": "there are only files here",
    "volume": "a part of reading the file, without a model that could be missing",
    "sound_search": "the search by a description uses this app's own vectors",
}
_ON: Final = "on"
_ON_AFTER_RESTART: Final = "on after restart"
NOT_INSTALLED: Final = "not_installed"
NOT_OFFERED: Final = "not_offered"
# This app's code beside the contract's own: the contract gives this state without a reason.
AFTER_RESTART: Final = "after_restart"
# The form of a reason the database takes (`analysis_runs.slot_reason`).
CODE: Final = re.compile(r"[a-z][a-z0-9_-]{0,63}")


@dataclass(frozen=True)
class SlotOff:
    reason: str  # a code, as in `AnalysisSlotReport.reason`, or one of this app's (`reasons.WHY`)
    defaults: tuple[str, ...] = ()  # the model sets a new install takes for it
    choices: tuple[str, ...] = ()  # every set that could serve it


def feature(slot: str) -> str:
    return SPEECH.get(slot, f"jobs.analysis.{slot}")


def slots_off(capacity: pb.CapacityResponse) -> dict[str, SlotOff]:
    """The slots the engine would not run now, and why. A paused one is here although its feature is
    offered: a job may ask for it, and gets the same reason."""
    return _off(capacity, {slot: (name, feature(slot)) for slot, name in ANALYSIS.items()})


def sound_off(capacity: pb.CapacityResponse) -> dict[str, SlotOff]:
    """As `slots_off`, for the jobs of `SOUND`."""
    return _off(capacity, SOUND)


def finder_off(capacity: pb.CapacityResponse) -> SlotOff | None:
    """Why the engine does not find the places of a sound itself, or None when it says that it does. No
    feature speaks for it, so an engine that says nothing of it has none."""
    row = next((r for r in capacity.capabilities if r.name == SPAN_FINDER), None)
    if row is None or SOUND["separation"][1] not in capacity.features:
        return SlotOff(NOT_OFFERED)
    return _slot_off(row, _reason(row, offered=True))


def _off(
    capacity: pb.CapacityResponse, switches: Mapping[str, tuple[str, str]]
) -> dict[str, SlotOff]:
    rows = {row.name: row for row in capacity.capabilities}
    found = {}
    for slot, (name, needs) in switches.items():
        row = rows.get(name)
        off = _slot_off(row, _reason(row, offered=needs in capacity.features))
        if off is not None:
            found[slot] = off
    return found


def _slot_off(row: pb.CapabilityStatus | None, reason: str | None) -> SlotOff | None:
    if reason is None:
        return None
    choices = row.choices if row is not None else ()
    return SlotOff(
        reason, tuple(c.set for c in choices if c.is_default), tuple(c.set for c in choices)
    )


def _reason(row: pb.CapabilityStatus | None, *, offered: bool) -> str | None:
    if row is None or row.state == _ON:
        return None if offered else NOT_OFFERED
    if row.state == _ON_AFTER_RESTART:
        return AFTER_RESTART
    return row.reason if CODE.fullmatch(row.reason) else NOT_OFFERED
