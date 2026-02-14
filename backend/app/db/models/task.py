"""
Task Database Model

Represents a background processing task.
"""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.core.constants import TaskStatus
from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.audio_file import AudioFile
    from app.db.models.separation_result import SeparationResult


class Task(Base):
    """
    Task model for tracking background processing tasks.

    Attributes:
        task_type: Type of task (diarization, separation, etc.)
        status: Current task status
        progress: Progress percentage (0-100)
        file_id: Associated audio file (optional)
        celery_task_id: Celery task ID for tracking
        parameters: Task parameters as JSON
        result: Task result as JSON
        error: Error message if failed
        started_at: When task started processing
        completed_at: When task completed
    """

    __tablename__ = "tasks"
    __table_args__ = (Index("ix_task_file_type_status", "file_id", "task_type", "status"),)

    # Task info
    task_type = Column(String(50), nullable=False, index=True)
    status = Column(
        String(20),
        nullable=False,
        default=TaskStatus.PENDING,
        index=True,
    )
    progress = Column(Float, default=0.0)

    # Celery integration
    celery_task_id = Column(String(255), nullable=True, index=True)

    # Task data
    parameters = Column(JSONB, nullable=True, default=dict)
    result = Column(JSONB, nullable=True)
    error = Column(Text, nullable=True)

    # Timing
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Foreign keys
    file_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audio_files.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # Relationships
    file: Mapped[Optional["AudioFile"]] = relationship(
        "AudioFile",
        back_populates="tasks",
    )

    separation_results: Mapped[list["SeparationResult"]] = relationship(
        "SeparationResult",
        back_populates="task",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def is_pending(self) -> bool:
        """Check if task is pending."""
        return self.status == TaskStatus.PENDING

    @property
    def is_processing(self) -> bool:
        """Check if task is currently processing."""
        return self.status == TaskStatus.PROCESSING

    @property
    def is_completed(self) -> bool:
        """Check if task completed successfully."""
        return self.status == TaskStatus.COMPLETED

    @property
    def is_failed(self) -> bool:
        """Check if task failed."""
        return self.status == TaskStatus.FAILED

    @property
    def is_finished(self) -> bool:
        """Check if task is in a terminal state."""
        return self.status in [
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        ]

    def __repr__(self) -> str:
        return f"<Task(id={self.id}, type='{self.task_type}', status='{self.status}')>"
