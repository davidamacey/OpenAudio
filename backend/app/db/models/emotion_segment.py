"""
EmotionSegment Database Model

Represents a detected emotion segment in audio files.
"""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import Column, Float, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile
    from app.db.models.speaker_segment import SpeakerSegment


class EmotionSegment(Base):
    """
    EmotionSegment model for emotion detection results.

    Attributes:
        file_id: Source audio file
        speaker_segment_id: Optional link to diarization segment
        start_time: Segment start time in seconds
        end_time: Segment end time in seconds
        emotion: Detected emotion label
        confidence: Detection confidence score
        scores: Full emotion distribution as JSON
        model: Detection model used (e.g., "emotion2vec_plus")
        emotion_metadata: Additional metadata as JSON
    """

    __tablename__ = "emotion_segments"
    __table_args__ = (Index("ix_emotion_segment_file_start", "file_id", "start_time"),)

    # Timing
    start_time = Column(Float, nullable=False, index=True)
    end_time = Column(Float, nullable=False, index=True)

    # Emotion detection
    emotion = Column(String(50), nullable=False, index=True)
    confidence = Column(Float, nullable=True)
    scores = Column(JSONB, nullable=True)

    # Model
    model = Column(String(50), nullable=True, default="emotion2vec_plus")

    # Additional data
    emotion_metadata = Column(JSONB, nullable=True, default=dict)

    # Foreign keys
    file_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audio_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    speaker_segment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("speaker_segments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Relationships
    file: Mapped["AudioFile"] = relationship(
        "AudioFile",
        back_populates="emotion_segments",
    )

    speaker_segment: Mapped[Optional["SpeakerSegment"]] = relationship(
        "SpeakerSegment",
        back_populates="emotion_segments",
    )

    @property
    def duration(self) -> float:
        """Duration of the segment in seconds."""
        return self.end_time - self.start_time

    def __repr__(self) -> str:
        return f"<EmotionSegment(id={self.id}, emotion='{self.emotion}', start={self.start_time:.2f}, confidence={self.confidence:.2f})>"
