"""
VadSegment Database Model

Represents a voice activity detection segment in audio files.
"""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Column, Float, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile


class VadSegment(Base):
    """
    VadSegment model for voice activity detection results.

    Attributes:
        file_id: Source audio file
        start_time: Segment start time in seconds
        end_time: Segment end time in seconds
        confidence: Detection confidence score
        is_speech: Whether segment is speech (True) or silence (False)
        model: Detection model used (e.g., "silero_vad")
        vad_metadata: Additional metadata as JSON
    """

    __tablename__ = "vad_segments"
    __table_args__ = (Index("ix_vad_segment_file_speech", "file_id", "is_speech"),)

    # Timing
    start_time = Column(Float, nullable=False, index=True)
    end_time = Column(Float, nullable=False, index=True)

    # Detection
    confidence = Column(Float, nullable=True)
    is_speech = Column(Boolean, default=True, nullable=False)

    # Model
    model = Column(String(50), nullable=True, default="silero_vad")

    # Additional data
    vad_metadata = Column(JSONB, nullable=True, default=dict)

    # Foreign keys
    file_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audio_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Relationships
    file: Mapped["AudioFile"] = relationship(
        "AudioFile",
        back_populates="vad_segments",
    )

    @property
    def duration(self) -> float:
        """Duration of the segment in seconds."""
        return self.end_time - self.start_time

    def __repr__(self) -> str:
        return f"<VadSegment(id={self.id}, speech={self.is_speech}, start={self.start_time:.2f}, end={self.end_time:.2f})>"
