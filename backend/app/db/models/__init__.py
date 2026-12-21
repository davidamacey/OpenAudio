"""Every ORM model, imported once so `Base.metadata` is complete for Alembic and the app."""

from app.db.models.analysis import AnalysisRun, AudioFeatures, ModelVersion
from app.db.models.audit import AuditEvent
from app.db.models.jobs import Job, JobOutput, Setting
from app.db.models.labels import Annotation, LabelClass, TranscriptWord
from app.db.models.media import Collection, CollectionRecording, Recording
from app.db.models.speakers import EMBEDDING_DIM, Identity, Speaker

__all__ = [
    "EMBEDDING_DIM",
    "AnalysisRun",
    "Annotation",
    "AudioFeatures",
    "AuditEvent",
    "Collection",
    "CollectionRecording",
    "Identity",
    "Job",
    "JobOutput",
    "LabelClass",
    "ModelVersion",
    "Recording",
    "Setting",
    "Speaker",
    "TranscriptWord",
]
