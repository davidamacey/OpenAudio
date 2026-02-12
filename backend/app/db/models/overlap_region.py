"""
OverlapRegion Database Model

Represents a region where multiple speakers overlap in an audio file.
"""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import Column, Float, ForeignKey
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile


class OverlapRegion(Base):
    __tablename__ = "overlap_regions"

    file_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audio_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_time = Column(Float, nullable=False)
    end_time = Column(Float, nullable=False)
    speaker_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=False)

    # Relationships
    file: Mapped[Optional["AudioFile"]] = relationship(
        "AudioFile",
        back_populates="overlap_regions",
    )

    def __repr__(self) -> str:
        return f"<OverlapRegion(id={self.id}, file_id={self.file_id}, start={self.start_time}, end={self.end_time})>"
