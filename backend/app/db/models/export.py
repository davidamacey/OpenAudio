"""
Export Database Model

Represents an exported audio file or collection.
"""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import Column, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.collection import Collection


class Export(Base):
    __tablename__ = "exports"

    collection_id = Column(
        UUID(as_uuid=True),
        ForeignKey("collections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name = Column(String(255), nullable=False)
    export_type = Column(String(50), nullable=False, index=True)
    params = Column(JSONB, nullable=True)
    minio_key = Column(String(500), nullable=True)

    # Relationships
    collection: Mapped[Optional["Collection"]] = relationship(
        "Collection",
        back_populates="exports",
    )

    def __repr__(self) -> str:
        return f"<Export(id={self.id}, name='{self.name}', type='{self.export_type}')>"
