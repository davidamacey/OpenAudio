"""User model for authentication."""

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    """
    User account model.

    Stores authentication credentials and account status.
    Uses explicit tablename to avoid PostgreSQL reserved word 'user'.
    """

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(512), nullable=False)
    password_hash_version: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pbkdf2_sha256"
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Account lockout (FedRAMP AC-7)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lockout_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Audit fields
    last_login_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_changed_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Auth type (future: ldap, oidc)
    auth_type: Mapped[str] = mapped_column(String(20), nullable=False, default="local")

    # Relationships
    refresh_tokens = relationship(
        "RefreshToken", back_populates="user", cascade="all, delete-orphan"
    )
