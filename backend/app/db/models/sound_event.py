"""
SoundEvent Database Model

Represents a detected sound event in audio files.
"""

from typing import TYPE_CHECKING

from sqlalchemy import Column, Float, ForeignKey, String
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile


class SoundEvent(Base):
    """
    SoundEvent model for sound event detection results.

    Attributes:
        file_id: Source audio file
        label: Event label (e.g., "Dog", "Speech", "Music")
        category: Event category (e.g., "Animal", "Human", "Music")
        start_time: Event start time in seconds
        end_time: Event end time in seconds
        confidence: Detection confidence score
        embedding: CLAP embedding for the event (optional)
        event_metadata: Additional metadata as JSON
    """

    __tablename__ = "sound_events"

    # Event classification
    label = Column(String(255), nullable=False, index=True)
    category = Column(String(100), nullable=True, index=True)

    # Detection model (yamnet, beats, ast)
    model = Column(String(50), nullable=True, index=True, default="yamnet")

    # Timing
    start_time = Column(Float, nullable=False, index=True)
    end_time = Column(Float, nullable=False, index=True)

    # Confidence
    confidence = Column(Float, nullable=True)

    # Optional CLAP embedding (512-dim)
    embedding = Column(ARRAY(Float), nullable=True)

    # Additional data
    event_metadata = Column(JSONB, nullable=True, default=dict)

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
        back_populates="events",
    )

    @property
    def duration(self) -> float:
        """Duration of the event in seconds."""
        return self.end_time - self.start_time

    def __repr__(self) -> str:
        return f"<SoundEvent(id={self.id}, label='{self.label}', start={self.start_time:.2f}, confidence={self.confidence:.2f})>"
