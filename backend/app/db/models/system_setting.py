"""
SystemSetting Database Model

Represents a system configuration setting.
"""

from sqlalchemy import Column, DateTime, Integer, String, Text, func

from app.db.base import Base


class SystemSetting(Base):
    __tablename__ = "system_settings"

    # Override UUID PK from Base with Integer autoincrement
    id = Column(Integer, primary_key=True, autoincrement=True)

    key = Column(String(100), unique=True, nullable=False, index=True)
    value = Column(Text, nullable=True)
    description = Column(Text, nullable=True)

    # Override: only updated_at, no created_at
    created_at = None  # type: ignore[assignment]
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<SystemSetting(id={self.id}, key='{self.key}')>"
