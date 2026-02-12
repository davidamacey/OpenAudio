"""
Security Module - Password Hashing & JWT Token Management

FIPS 140-3 / NIST SP 800-132 compliant password hashing using PBKDF2-SHA256
with 600,000 iterations.
"""

import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# PBKDF2-SHA256 with 600,000 iterations (NIST SP 800-132 2024 / FIPS 140-3)
pwd_context = CryptContext(
    schemes=["pbkdf2_sha256"],
    deprecated="auto",
    pbkdf2_sha256__rounds=600_000,
)


def get_password_hash(password: str) -> str:
    """Hash a password using PBKDF2-SHA256 with 600k iterations."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    subject: str,
    role: str = "user",
    expires_delta: timedelta | None = None,
) -> str:
    """
    Create a JWT access token.

    Args:
        subject: User ID (UUID string).
        role: User role ("user" or "admin").
        expires_delta: Custom expiration time.

    Returns:
        Encoded JWT string.
    """
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES))

    claims = {
        "sub": str(subject),
        "role": role,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(claims, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(
    subject: str,
    role: str = "user",
    expires_delta: timedelta | None = None,
) -> tuple[str, str]:
    """
    Create a JWT refresh token.

    Args:
        subject: User ID (UUID string).
        role: User role.
        expires_delta: Custom expiration time.

    Returns:
        Tuple of (encoded_token, jti).
    """
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS))
    jti = str(uuid.uuid4())

    claims = {
        "sub": str(subject),
        "role": role,
        "type": "refresh",
        "jti": jti,
        "iat": now,
        "exp": expire,
    }
    encoded = jwt.encode(claims, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded, jti


def decode_token(token: str) -> dict:
    """
    Decode and validate a JWT token.

    Args:
        token: Encoded JWT string.

    Returns:
        Decoded claims dictionary.

    Raises:
        JWTError: If token is invalid or expired.
    """
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
