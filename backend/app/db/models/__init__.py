"""Every ORM model, imported once so `Base.metadata` is complete for Alembic and the app."""

from app.db.models.analysis import (
    AnalysisRun,
    AudioFeatures,
    ModelVersion,
    RecordingLoudness,
    RunScores,
)
from app.db.models.jobs import Job, JobOutput, Setting
from app.db.models.labels import Annotation, LabelClass, TranscriptWord
from app.db.models.media import Collection, CollectionRecording, Recording
from app.db.models.speakers import EMBEDDING_DIM, Identity, Speaker
from app.db.models.understanding import (
    AUDIO_EMBEDDING_DIM,
    AudioWindow,
    QualityScore,
    RecordingMatch,
    RecordingQuestion,
)

__all__ = [
    "AUDIO_EMBEDDING_DIM",
    "EMBEDDING_DIM",
    "AnalysisRun",
    "Annotation",
    "AudioFeatures",
    "AudioWindow",
    "Collection",
    "CollectionRecording",
    "Identity",
    "Job",
    "JobOutput",
    "LabelClass",
    "ModelVersion",
    "QualityScore",
    "Recording",
    "RecordingLoudness",
    "RecordingMatch",
    "RecordingQuestion",
    "RunScores",
    "Setting",
    "Speaker",
    "TranscriptWord",
]
