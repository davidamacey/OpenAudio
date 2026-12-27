"""Which engine feature each request field needs, checked before anything is sent.

proto3 drops a field the receiver does not know without a word, so an older engine would ignore part of a
request and answer as if it had obeyed. The contract's rule 2 (engine-contract/engine.proto) closes that:
a request lists the features its populated fields need, and an engine refuses one it does not have.

`_FIELDS` names every field of the requests this app sends. A field that is not here cannot be sent, and a
test compares the table with the contract, so a contract with a new field needs a decision here first.
"""

from __future__ import annotations

from typing import Final

from google.protobuf.descriptor import FieldDescriptor
from google.protobuf.message import Message

from app.engine._gen import engine_pb2 as pb
from app.engine.errors import EngineRefused

CONTRACT_MAJOR: Final = 1
_PACKAGE: Final = "ot_engine.v1."

StampedRequest = (
    pb.SubmitRequest
    | pb.SeparateRequest
    | pb.DenoiseRequest
    | pb.LoudnessRequest
    | pb.EmbedAudioQueryRequest
)

# Fields every engine of this major understands.
_ANY: Final = ""

# Message -> feature -> its fields.
_FIELDS: Final[dict[str, dict[str, str]]] = {
    "SubmitRequest": {
        _ANY: "job_id file_ref source audio_stream_index declared_duration_s asr priority"
        " fairness_key deadline_s required_features analysis",
        "jobs.diarize": "diarization",
        "jobs.external_transcript": "external_transcript",
        "jobs.assembly": "assembly",
        "jobs.collect": "hold_until_collected",
        "result.waveform": "return_waveform",
    },
    "Source": {_ANY: "s3 scratch_path presigned_url reduced_to_hz"},
    "S3Object": {_ANY: "bucket key version_id"},
    "TimeSpan": {_ANY: "start_s end_s"},
    "AnalysisOptions": {
        _ANY: "windows sound_prompts event_thresholds event_threshold scores top_k embeddings_f16"
        " grace_s",
        "jobs.analysis.events": "events",
        "jobs.analysis.affect": "affect",
        "jobs.analysis.quality": "quality",
        "jobs.analysis.language": "language",
        "jobs.analysis.audio_embed": "audio_embed",
        "jobs.analysis.sound_spans": "sound_spans",
        "jobs.analysis.delivery": "delivery voice_report",
        "jobs.analysis.noise": "noise",
    },
    "AnalysisWindow": {_ANY: "id start_s end_s speaker slots"},
    "LabelThreshold": {_ANY: "label threshold"},
    "AsrOptions": {
        "jobs.asr": "model on_unsupported language task beam batch_class_cap vad hotwords"
        " initial_prompt hallucination_silence_threshold repetition_penalty word_timestamps",
        "jobs.align": "align_languages",
        "jobs.asr.whisper_model": "whisper_model",
        "jobs.asr.deployment_choice": "deployment_choice",
    },
    "Vad": {_ANY: "enabled onset offset min_silence_ms min_speech_ms speech_pad_ms"},
    "DiarizationOptions": {
        _ANY: "enabled return_centroids detect_overlap overlap_min_duration_s",
        "jobs.gender": "request_gender",
    },
    "ExternalTranscript": {_ANY: "language segments"},
    "Segment": {_ANY: "text start_s end_s words"},
    "Word": {_ANY: "word start_s end_s probability"},
    "AssemblyOptions": {
        _ANY: "boundary",
        "jobs.assembly.assigned": "deduplicate smoothing drop_fillers",
    },
    "SmoothingOptions": {
        _ANY: "enabled max_island_words max_island_duration_s min_flank_words min_silent_gap_s"
        " margin_threshold"
    },
    "BoundaryOptions": {
        _ANY: "acoustic_recheck_enabled acoustic_cosine_margin acoustic_max_word_dur_s"
    },
    "SeparateRequest": {
        _ANY: "deadline_s priority fairness_key required_features",
        "media.separate": "file_ref source audio_stream_index span prompt sound_spans find_spans"
        " model preset residual seed audio_format",
    },
    "DenoiseRequest": {
        _ANY: "deadline_s priority fairness_key required_features",
        "media.denoise": "file_ref source audio_stream_index span model audio_format strength",
    },
    "LoudnessRequest": {
        _ANY: "deadline_s required_features",
        "media.loudness": "file_ref source audio_stream_index",
    },
    "EmbedAudioQueryRequest": {
        _ANY: "priority fairness_key required_features",
        "text.embed_audio_query": "model_id texts",
    },
}

# Enum fields whose value decides. Only `hosted` asks the engine to be stricter than it would be.
_CATALOG_PROFILE: Final = {
    "CATALOG_PROFILE_UNSPECIFIED": _ANY,
    "CATALOG_PROFILE_SELF_HOSTED": _ANY,
    "CATALOG_PROFILE_HOSTED": "jobs.catalog_profile",
}
_VALUES: Final[dict[str, dict[str, str]]] = {
    "SubmitRequest.catalog_profile": _CATALOG_PROFILE,
    "SeparateRequest.catalog_profile": _CATALOG_PROFILE,
    "DenoiseRequest.catalog_profile": _CATALOG_PROFILE,
    "AsrOptions.family": {
        "ASR_FAMILY_UNSPECIFIED": _ANY,
        "ASR_FAMILY_AUTO": "jobs.asr",
        "ASR_FAMILY_PARAKEET": "jobs.asr",
        "ASR_FAMILY_WHISPER": "jobs.asr",
        "ASR_FAMILY_EXTERNAL": _ANY,
    },
    "AssemblyOptions.mode": {
        "ASSEMBLY_MODE_UNSPECIFIED": _ANY,
        "ASSEMBLY_MODE_RAW": _ANY,
        "ASSEMBLY_MODE_ASSIGNED": "jobs.assembly.assigned",
    },
}

FIELD_FEATURES: Final[dict[str, str | dict[str, str]]] = {
    f"{message}.{name}": feature
    for message, features in _FIELDS.items()
    for feature, names in features.items()
    for name in names.split()
} | _VALUES


def needed_features(request: StampedRequest) -> set[str]:
    """The features the populated fields of `request` need."""
    found: set[str] = set()
    _collect(request, found)
    return found - {_ANY}


def stamp(request: StampedRequest, offered: frozenset[str], method: str) -> None:
    """Write what `request` needs into it; `EngineRefused` when the engine does not offer all of it."""
    needed = needed_features(request)
    if missing := sorted(needed - offered):
        raise EngineRefused(
            f"the engine does not offer {', '.join(missing)}",
            method=method,
            reason="UNKNOWN_FEATURE",
        )
    del request.required_features[:]
    request.required_features.extend(sorted(needed))


def check_version(reply: pb.CapacityResponse, method: str) -> None:
    """Refuse an engine of another contract major: its fields may mean something else."""
    version = reply.contract_version
    if version.major != CONTRACT_MAJOR:
        raise EngineRefused(
            f"the engine speaks contract {version.major}.{version.minor}, this app {CONTRACT_MAJOR}.x",
            method=method,
            reason="CONTRACT",
        )


def _collect(message: Message, found: set[str]) -> None:
    for field, value in message.ListFields():
        found.add(_feature(field, value))
        if field.message_type is not None:
            for item in value if field.is_repeated else [value]:
                _collect(item, found)


def _feature(field: FieldDescriptor, value: int) -> str:
    # `full_name` is ot_engine.v1.<message>.<field>; no request nests a message type in another.
    entry = FIELD_FEATURES[field.full_name.removeprefix(_PACKAGE)]
    if isinstance(entry, str):
        return entry
    values = field.enum_type.values_by_number if field.enum_type is not None else {}
    return entry[values[value].name]
