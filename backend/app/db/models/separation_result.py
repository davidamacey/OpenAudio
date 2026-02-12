"""
SeparationResult Database Model

Represents the result of an audio source separation task.
"""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import Column, Float, ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task


class SeparationResult(Base):
    __tablename__ = "separation_results"

    task_id = Column(
        UUID(as_uuid=True),
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audio_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_name = Column(String(100), nullable=False, index=True)
    description = Column(Text, nullable=True)
    stems = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    start_time = Column(Float, nullable=True)
    end_time = Column(Float, nullable=True)

    # Relationships
    task: Mapped[Optional["Task"]] = relationship(
        "Task",
        back_populates="separation_results",
    )
    file: Mapped[Optional["AudioFile"]] = relationship(
        "AudioFile",
        back_populates="separation_results",
    )

    def __repr__(self) -> str:
        return f"<SeparationResult(id={self.id}, model={self.model_name}, file_id={self.file_id})>"
