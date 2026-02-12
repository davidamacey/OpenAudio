"""
Collection Database Model

Represents a collection of audio files for organization and cross-file analysis.
"""

from typing import TYPE_CHECKING

from sqlalchemy import Column, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile
    from app.db.models.export import Export
    from app.db.models.speaker import Speaker


class Collection(Base):
    """
    Collection model for organizing audio files.

    Attributes:
        name: Collection name
        description: Optional description
        collection_metadata: Additional metadata as JSON
        files: Related audio files
        speakers: Cross-file speakers in this collection
    """

    __tablename__ = "collections"

    # Fields
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    collection_metadata = Column(JSONB, nullable=True, default=dict)

    # Relationships - lazy="select" (default) to avoid loading everything on list queries.
    # Use selectinload() explicitly when full data is needed.
    files: Mapped[list["AudioFile"]] = relationship(
        "AudioFile",
        back_populates="collection",
        cascade="save-update, merge",
    )

    speakers: Mapped[list["Speaker"]] = relationship(
        "Speaker",
        back_populates="collection",
        cascade="save-update, merge",
    )

    exports: Mapped[list["Export"]] = relationship(
        "Export",
        back_populates="collection",
        cascade="save-update, merge",
    )

    @property
    def file_count(self) -> int:
        """Number of files in the collection."""
        return len(self.files) if self.files else 0

    @property
    def total_duration(self) -> float:
        """Total duration of all files in seconds."""
        if not self.files:
            return 0.0
        return sum(f.duration or 0 for f in self.files)

    def __repr__(self) -> str:
        return f"<Collection(id={self.id}, name='{self.name}', files={self.file_count})>"
