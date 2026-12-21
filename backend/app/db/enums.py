"""Value lists of the Postgres enums. Released revisions carry frozen copies; never import these there."""

from __future__ import annotations

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


class Derivation(StrEnum):
    original = "original"
    cleaned = "cleaned"
    stem = "stem"
    residual = "residual"
    excerpt = "excerpt"
    trimmed = "trimmed"
    redacted = "redacted"


class Origin(StrEnum):
    upload = "upload"
    url = "url"
    import_ = "import"
    derived = "derived"


class RecordingStatus(StrEnum):
    ingesting = "ingesting"
    ready = "ready"
    failed = "failed"


class ModelTask(StrEnum):
    vad = "vad"
    diarization = "diarization"
    embedding = "embedding"
    events = "events"
    emotion = "emotion"
    transcription = "transcription"
    enhance = "enhance"
    separation = "separation"
    features = "features"


class RunStatus(StrEnum):
    running = "running"
    succeeded = "succeeded"
    failed = "failed"


class Layer(StrEnum):
    speech = "speech"
    speaker = "speaker"
    overlap = "overlap"
    event = "event"
    emotion = "emotion"
    transcript = "transcript"
    label = "label"


class Source(StrEnum):
    model = "model"
    model_edited = "model_edited"
    human = "human"


class JobKind(StrEnum):
    ingest = "ingest"
    url_import = "url_import"
    analyze = "analyze"
    vad = "vad"
    diarization = "diarization"
    events = "events"
    emotion = "emotion"
    transcription = "transcription"
    features = "features"
    enhance = "enhance"
    separation = "separation"
    export = "export"
    cluster = "cluster"
    align = "align"
    trim = "trim"
    split_ = "split"
    redact = "redact"
    batch = "batch"
    pipeline = "pipeline"


class JobStatus(StrEnum):
    queued = "queued"
    running = "running"
    cancelling = "cancelling"
    succeeded = "succeeded"
    failed = "failed"
    cancelled = "cancelled"
    skipped = "skipped"


TERMINAL_STATUSES = frozenset(
    {JobStatus.succeeded, JobStatus.failed, JobStatus.cancelled, JobStatus.skipped}
)


class RequestedVia(StrEnum):
    ui = "ui"
    tool = "tool"
    upload = "upload"
    retry = "retry"


class OutputKind(StrEnum):
    audio = "audio"
    labels = "labels"
    archive = "archive"
    report = "report"


def pg_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """A native Postgres enum that stores the member values, not the Python names."""
    return SAEnum(
        enum_cls,
        name=name,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )
