"""The capability names of this app against the engine's own list.

An engine that renames a capability, or drops one, answers without the row this app looks for, and a row
that is not there reads as "nothing speaks against it". So the names are pinned here."""

from __future__ import annotations

from app.engine import capability

# `engine/config/capabilities.toml` of OpenTranscribe, branch next/audio-engine, commit 1d91447b4c of
# 2026-12-24: every table, with its `slot` (the field of `AnalysisOptions`) where it has one. The engine
# advertises one row for each (`capability::rows`), whatever is installed.
ENGINE = {
    "transcription": None,
    "speakers": None,
    "gender": None,
    "pii": None,
    "toxicity": None,
    "search_text": None,
    "chat_rerank": None,
    "word_align": None,
    "live_streaming": None,
    "events": "events",
    "emotion": "affect",
    "quality": "quality",
    "noise_level": "noise",
    "volume": None,
    "noise_removal": None,
    "delivery": "delivery",
    "spoken_language": "language",
    "sound_search": "audio_embed",
    "sound_spans": "sound_spans",
    "separation": None,
}
USED = {
    *capability.ANALYSIS.values(),
    *(name for name, _feature in capability.SOUND.values()),
    capability.SPAN_FINDER,
}


def test_every_capability_of_the_engine_is_used_or_listed() -> None:
    """A new one needs a decision: a switch of this app, or a reason in `NOT_USED`."""
    assert USED | capability.NOT_USED.keys() == ENGINE.keys()
    assert not USED & capability.NOT_USED.keys()
    assert all(capability.NOT_USED.values())


def test_a_slot_is_switched_by_the_capability_the_engine_gives_it() -> None:
    ours = {
        name: slot for slot, name in capability.ANALYSIS.items() if slot not in capability.SPEECH
    }
    assert ours == {name: ENGINE[name] for name in ours}
