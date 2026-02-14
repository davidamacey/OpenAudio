"""
SpeakerSegment Database Model

Represents a time segment where a speaker is talking.
"""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Column, Float, ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile
    from app.db.models.emotion_segment import EmotionSegment
    from app.db.models.speaker import Speaker


class SpeakerSegment(Base):
    """
    SpeakerSegment model for speaker diarization results.

    Attributes:
        file_id: Source audio file
        speaker_id: Associated speaker
        start_time: Segment start time in seconds
        end_time: Segment end time in seconds
        confidence: Diarization confidence score
        is_overlap: Whether segment overlaps with other speakers
        segment_metadata: Additional metadata as JSON
    """

    __tablename__ = "speaker_segments"
    __table_args__ = (Index("ix_speaker_segment_file_start", "file_id", "start_time"),)

    # Timing
    start_time = Column(Float, nullable=False, index=True)
    end_time = Column(Float, nullable=False, index=True)

    # Confidence and flags
    confidence = Column(Float, nullable=True)
    is_overlap = Column(Boolean, default=False, nullable=False)

    # Additional data
    segment_metadata = Column(JSONB, nullable=True, default=dict)

    # Foreign keys
    file_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audio_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    speaker_id = Column(
        UUID(as_uuid=True),
        ForeignKey("speakers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Relationships
    file: Mapped["AudioFile"] = relationship(
        "AudioFile",
        back_populates="segments",
    )

    speaker: Mapped["Speaker"] = relationship(
        "Speaker",
        back_populates="segments",
    )

    emotion_segments: Mapped[list["EmotionSegment"]] = relationship(
        "EmotionSegment",
        back_populates="speaker_segment",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def duration(self) -> float:
        """Duration of the segment in seconds."""
        return self.end_time - self.start_time

    def __repr__(self) -> str:
        return f"<SpeakerSegment(id={self.id}, speaker={self.speaker_id}, start={self.start_time:.2f}, end={self.end_time:.2f})>"
