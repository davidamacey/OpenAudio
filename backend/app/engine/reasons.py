"""Why a slot has no result, or a part of one, and what a job did other than asked, in words: for a job's
summary and for the page."""

from __future__ import annotations

from typing import Final

from app.engine.analysis_result import MALFORMED, NO_REPORT
from app.engine.capability import AFTER_RESTART, SPAN_FINDER
from app.engine.owner import with_advice

# The engine's word for a step without speech, also used when nobody looked for any.
NO_TURNS: Final = "no_turns"
# The operator keeps the step off (`AnalysisSettings.engine_steps_off`).
SWITCHED_OFF: Final = "switched_off"
# This install runs without the engine (`Settings.has_engine`): a choice, nothing to wait for.
NOT_DEPLOYED: Final = "not_deployed"
# The engine asks the model that wrote a job's transcript for its languages. Parakeet tells none, and then the
# engine calls the step not offered, although it does it in a job without a transcript.
TRANSCRIPT_ALONE: Final = "transcript_without_language"
# It should be there and did not answer (`engine_job.UNREACHABLE_FOR`).
UNREACHABLE: Final = "unreachable"

WHY: Final[dict[str, str]] = {
    "deadline": "it did not finish in time",
    "does_not_fit": "its model does not fit on the card",
    "no_room": "there was no room for its model on the card",
    "paused": "it is paused on the engine",
    "live_open": "live sessions had the card",
    "not_in_stack": "the engine has no model for it",
    "not_installed": "its model is not installed on the engine",
    "not_offered": "the engine does not offer it",
    "no_job": "the engine has its model, but no job can use it yet",
    "licence": "the licence of its model is not accepted on the engine",
    "load_failed": "its model could not be loaded",
    NO_TURNS: "there was no speech to judge",
    "needs_original": "it needs the original file",
    "hits_truncated": "more was found than a result holds",
    "result_too_large": "the recording is too long to keep the score of every window",
    # Ours.
    AFTER_RESTART: "the engine serves it after its next start",
    SWITCHED_OFF: "it is switched off in the settings",
    NOT_DEPLOYED: "the audio engine is not deployed on this install",
    TRANSCRIPT_ALONE: "the model that wrote the transcript does not tell languages, so run this step alone",
    UNREACHABLE: "the audio engine could not be reached",
    MALFORMED: "the engine's answer for it could not be read",
    NO_REPORT: "the engine did not say how it ended",
}


# This app's notices beside the engine's.
SPEAKER_COUNT: Final = "speaker_count_not_used"
ONE_LANGUAGE: Final = "one_language_per_file"
# The voice measures are a speaker's, and nobody looked for speakers.
NO_SPEAKERS: Final = "voices_without_speakers"
# About a speaker with a name or a link, who is the notice's detail.
SPEAKER_NOT_HEARD: Final = "speaker_not_heard"
SPEAKER_SPLIT: Final = "speaker_split"
# What a job did other than asked: the codes of `Provenance.asr_routing_reason` and `asr_warnings`.
NOTICES: Final[dict[str, str]] = {
    "auto_task_translate": "Whisper was used, because only it translates",
    "auto_language_not_supported": "Whisper was used, because Parakeet does not know this language",
    "auto_vocabulary": "Whisper was used, because only it takes a vocabulary",
    "lid_unsupported_language": "Whisper was used, because Parakeet does not know the language heard",
    "lid_low_confidence": "Whisper was used, because the language was not clear",
    "lid_recheck": "the language was checked a second time, and Whisper was used",
    "parakeet_not_served": "Whisper was used, because the engine has no Parakeet now",
    "only_family_installed": "the engine has one kind of speech model, so the language did not choose it",
    "language_not_checked": "nothing checked that the speech is in a language this model knows",
    "vocabulary_not_applied": "this model takes no vocabulary",
    "language_forced": "this model knows English only, so the language asked for was not used",
    SPEAKER_COUNT: "the number of speakers given was not used, the engine finds it itself",
    ONE_LANGUAGE: "one transcript has one language, so parts in another may be wrong",
    NO_SPEAKERS: "voice measures belong to a speaker, so run speaker detection to keep them",
    SPEAKER_NOT_HEARD: "a speaker with a name or a link was not found again and stays in the list",
    SPEAKER_SPLIT: "a speaker is now more than one, and the name and the link are with the one who shares "
    "most of the turns",
}


def notice_in_words(code: str, detail: str = "") -> str:
    """A sentence, also for a code of a newer engine."""
    said = NOTICES.get(code, f"the engine says {code}")
    return f"Note: {said}{f' ({detail})' if detail else ''}."


# What a job of `capability.SOUND` does, by its model task, what a separation may do before it, and
# a step whose name is no word.
_SOUND_NAMES: Final = {
    "enhance": "noise removal",
    "separation": "sound separation",
    "sound_quality": "sound quality",
    SPAN_FINDER: "search for the places of a sound",
}


def off_in_words(task: str, reason: str) -> str:
    """Why nothing can do this now, for one who asks for it."""
    return f"no {_SOUND_NAMES.get(task, task)}: {in_words(reason)}"


def in_words(reason: str) -> str:
    """The engine's code or ours; a newer engine may have codes this list lacks."""
    return with_advice(WHY.get(reason, f"the engine says {reason}"), reason)
