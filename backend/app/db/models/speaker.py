"""
Speaker Database Model

Represents a detected or identified speaker in audio files.
"""

from typing import TYPE_CHECKING, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile
    from app.db.models.collection import Collection
    from app.db.models.speaker_segment import SpeakerSegment


class Speaker(Base):
    """
    Speaker model for identified speakers.

    Attributes:
        name: Speaker name/label
        file_id: Source audio file
        collection_id: Collection for cross-file speakers
        embedding: Voice embedding vector (256-dim for PyAnnote v4)
        verified: Whether speaker identity is verified
        speaker_metadata: Additional metadata as JSON
    """

    __tablename__ = "speakers"

    # Basic info
    name = Column(String(255), nullable=False, index=True)
    verified = Column(Boolean, default=False, nullable=False)

    # Voice embedding (256-dim for WeSpeaker/PyAnnote v4)
    embedding = Column(Vector(256), nullable=True)
    embedding_model = Column(String(100), nullable=True)

    # Statistics
    total_speaking_time = Column(Float, default=0.0)
    segment_count = Column(Integer, default=0)

    # Additional data
    speaker_metadata = Column(JSONB, nullable=True, default=dict)

    # Foreign keys
    file_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audio_files.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    collection_id = Column(
        UUID(as_uuid=True),
        ForeignKey("collections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Relationships
    file: Mapped[Optional["AudioFile"]] = relationship(
        "AudioFile",
        back_populates="speakers",
    )

    collection: Mapped[Optional["Collection"]] = relationship(
        "Collection",
        back_populates="speakers",
    )

    segments: Mapped[list["SpeakerSegment"]] = relationship(
        "SpeakerSegment",
        back_populates="speaker",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def has_embedding(self) -> bool:
        """Check if speaker has an embedding."""
        return self.embedding is not None

    @property
    def average_segment_duration(self) -> float:
        """Average duration of speaker segments."""
        if not self.segments:
            return 0.0
        durations = [s.end_time - s.start_time for s in self.segments]
        return sum(durations) / len(durations)

    def __repr__(self) -> str:
        return f"<Speaker(id={self.id}, name='{self.name}', verified={self.verified})>"
