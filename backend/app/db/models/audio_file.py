"""
AudioFile Database Model

Represents an uploaded audio or video file.
"""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import BigInteger, Column, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_metrics import AudioMetrics
    from app.db.models.collection import Collection
    from app.db.models.emotion_segment import EmotionSegment
    from app.db.models.overlap_region import OverlapRegion
    from app.db.models.separation_result import SeparationResult
    from app.db.models.sound_event import SoundEvent
    from app.db.models.speaker import Speaker
    from app.db.models.speaker_segment import SpeakerSegment
    from app.db.models.task import Task
    from app.db.models.vad_segment import VadSegment


class AudioFile(Base):
    """
    AudioFile model for uploaded audio/video files.

    Attributes:
        name: Display name for the file
        original_filename: Original uploaded filename
        storage_path: Path in object storage (MinIO)
        file_size: Size in bytes
        file_format: File extension/format (wav, mp3, etc.)
        duration: Duration in seconds
        sample_rate: Audio sample rate
        channels: Number of audio channels
        bit_depth: Audio bit depth
        collection_id: Optional parent collection
        file_metadata: Additional metadata as JSON
    """

    __tablename__ = "audio_files"

    # File info
    name = Column(String(255), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    storage_path = Column(String(512), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    file_format = Column(String(20), nullable=False)
    file_hash = Column(
        String(64), nullable=True, index=True
    )  # SHA-256 hash for duplicate detection

    # Audio properties
    duration = Column(Float, nullable=True)
    sample_rate = Column(Integer, nullable=True)
    channels = Column(Integer, nullable=True)
    bit_depth = Column(Integer, nullable=True)

    # Additional data
    file_metadata = Column(JSONB, nullable=True, default=dict)

    # Foreign keys
    collection_id = Column(
        UUID(as_uuid=True),
        ForeignKey("collections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Relationships
    collection: Mapped[Optional["Collection"]] = relationship(
        "Collection",
        back_populates="files",
    )

    speakers: Mapped[list["Speaker"]] = relationship(
        "Speaker",
        back_populates="file",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    segments: Mapped[list["SpeakerSegment"]] = relationship(
        "SpeakerSegment",
        back_populates="file",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    events: Mapped[list["SoundEvent"]] = relationship(
        "SoundEvent",
        back_populates="file",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    metrics: Mapped[Optional["AudioMetrics"]] = relationship(
        "AudioMetrics",
        back_populates="file",
        uselist=False,
        cascade="all, delete-orphan",
    )

    tasks: Mapped[list["Task"]] = relationship(
        "Task",
        back_populates="file",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    overlap_regions: Mapped[list["OverlapRegion"]] = relationship(
        "OverlapRegion",
        back_populates="file",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    separation_results: Mapped[list["SeparationResult"]] = relationship(
        "SeparationResult",
        back_populates="file",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    vad_segments: Mapped[list["VadSegment"]] = relationship(
        "VadSegment",
        back_populates="file",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    emotion_segments: Mapped[list["EmotionSegment"]] = relationship(
        "EmotionSegment",
        back_populates="file",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def is_video(self) -> bool:
        """Check if file is a video format."""
        return self.file_format.lower() in ["mp4", "mkv", "avi", "mov", "webm"]

    @property
    def speaker_count(self) -> int:
        """Number of detected speakers."""
        return len(self.speakers) if self.speakers else 0

    @property
    def event_count(self) -> int:
        """Number of detected events."""
        return len(self.events) if self.events else 0

    def __repr__(self) -> str:
        return f"<AudioFile(id={self.id}, name='{self.name}', format='{self.file_format}')>"
