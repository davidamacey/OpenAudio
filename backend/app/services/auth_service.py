"""
Authentication Service

Business logic for user authentication, registration, and token management.
Implements FedRAMP AC-7 account lockout and JWT token rotation.
"""

import logging
import secrets
import string
from datetime import UTC, datetime, timedelta
from uuid import UUID

import redis
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.password_policy import validate_password
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_password_hash,
    verify_password,
)
from app.db.models.refresh_token import RefreshToken
from app.db.models.user import User
from app.schemas.user import TokenResponse

logger = logging.getLogger(__name__)

# Shared Redis connection pool for token revocation
_redis_pool = None


def _get_redis() -> redis.Redis:
    """Get a Redis client using the shared connection pool."""
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = redis.ConnectionPool.from_url(settings.REDIS_URL, decode_responses=True)
    return redis.Redis(connection_pool=_redis_pool)


class AuthService:
    """Service class for authentication operations."""

    def __init__(self, db: Session):
        self.db = db

    def authenticate(
        self,
        email: str,
        password: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[User, TokenResponse]:
        """
        Authenticate a user with email and password.

        Implements progressive account lockout per FedRAMP AC-7.

        Args:
            email: User email address.
            password: Plain-text password.
            ip_address: Client IP for audit logging.
            user_agent: Client user agent for audit logging.

        Returns:
            Tuple of (User, TokenResponse).

        Raises:
            AuthenticationError: On invalid credentials or locked account.
        """
        user = self.db.query(User).filter(User.email == email).first()

        if not user or not user.is_active:
            # Constant-time: hash a dummy password to prevent timing attacks
            verify_password(password, get_password_hash("dummy"))
            raise AuthenticationError("Invalid email or password")

        # Check lockout
        now = datetime.now(UTC)
        if user.locked_until and user.locked_until > now:
            remaining = int((user.locked_until - now).total_seconds())
            raise AccountLockedError(
                f"Account locked. Try again in {remaining // 60 + 1} minutes.",
                remaining_seconds=remaining,
            )

        # Verify password
        if not verify_password(password, user.hashed_password):
            user.failed_login_attempts += 1

            if user.failed_login_attempts >= settings.ACCOUNT_LOCKOUT_THRESHOLD:
                durations = settings.ACCOUNT_LOCKOUT_DURATIONS
                duration_idx = min(user.lockout_count, len(durations) - 1)
                lockout_minutes = durations[duration_idx]
                user.locked_until = now + timedelta(minutes=lockout_minutes)
                user.lockout_count += 1
                logger.warning(
                    "Account locked: email=%s, lockout_count=%d, duration=%d min",
                    email,
                    user.lockout_count,
                    lockout_minutes,
                )

            self.db.commit()
            raise AuthenticationError("Invalid email or password")

        # Success: reset lockout counters
        user.failed_login_attempts = 0
        user.last_login_at = now

        # Create token pair
        access_token = create_access_token(str(user.id), user.role)
        refresh_token_str, jti = create_refresh_token(str(user.id), user.role)

        # Store refresh token in DB
        refresh_token = RefreshToken(
            token_jti=jti,
            user_id=user.id,
            expires_at=now + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
            ip_address=ip_address,
            user_agent=user_agent[:512] if user_agent else None,
        )
        self.db.add(refresh_token)
        self.db.commit()

        return user, TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token_str,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    def register(
        self,
        email: str,
        password: str,
        full_name: str | None = None,
    ) -> User:
        """
        Register a new user.

        Args:
            email: User email address.
            password: Plain-text password (validated against policy).
            full_name: Optional full name.

        Returns:
            Created User.

        Raises:
            PasswordPolicyError: If password doesn't meet policy.
            DuplicateEmailError: If email already registered.
        """
        # Validate password policy
        result = validate_password(
            password,
            min_length=settings.PASSWORD_MIN_LENGTH,
            require_uppercase=settings.PASSWORD_REQUIRE_UPPERCASE,
            require_lowercase=settings.PASSWORD_REQUIRE_LOWERCASE,
            require_digit=settings.PASSWORD_REQUIRE_DIGIT,
            require_special=settings.PASSWORD_REQUIRE_SPECIAL,
            email=email,
        )
        if not result.is_valid:
            raise PasswordPolicyError(result.errors)

        # Check email uniqueness
        existing = self.db.query(User).filter(User.email == email).first()
        if existing:
            raise DuplicateEmailError("An account with this email already exists")

        # Create user
        user = User(
            email=email,
            full_name=full_name,
            hashed_password=get_password_hash(password),
            password_changed_at=datetime.now(UTC),
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def refresh_tokens(
        self,
        refresh_token_str: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        """
        Rotate refresh token and issue new token pair.

        Args:
            refresh_token_str: Current refresh token JWT.
            ip_address: Client IP for audit logging.
            user_agent: Client user agent for audit logging.

        Returns:
            New TokenResponse.

        Raises:
            AuthenticationError: If refresh token is invalid or revoked.
        """
        try:
            payload = decode_token(refresh_token_str)
        except JWTError:
            raise AuthenticationError("Invalid refresh token")

        if payload.get("type") != "refresh":
            raise AuthenticationError("Invalid token type")

        jti = payload.get("jti")
        if not jti:
            raise AuthenticationError("Invalid refresh token")

        # Look up in DB
        stored = self.db.query(RefreshToken).filter(RefreshToken.token_jti == jti).first()
        if not stored:
            raise AuthenticationError("Refresh token not found")

        if stored.revoked_at is not None:
            # Token reuse detected - revoke all user's tokens
            logger.warning("Refresh token reuse detected: user_id=%s", stored.user_id)
            self.db.query(RefreshToken).filter(
                RefreshToken.user_id == stored.user_id,
                RefreshToken.revoked_at.is_(None),
            ).update({"revoked_at": datetime.now(UTC)})
            self.db.commit()
            raise AuthenticationError("Token has been revoked")

        now = datetime.now(UTC)
        if stored.expires_at < now:
            raise AuthenticationError("Refresh token expired")

        # Check user is still active
        user = self.db.query(User).filter(User.id == stored.user_id).first()
        if not user or not user.is_active:
            raise AuthenticationError("User account is inactive")

        # Revoke old refresh token
        stored.revoked_at = now

        # Create new token pair
        access_token = create_access_token(str(user.id), user.role)
        new_refresh_str, new_jti = create_refresh_token(str(user.id), user.role)

        new_refresh = RefreshToken(
            token_jti=new_jti,
            user_id=user.id,
            expires_at=now + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
            ip_address=ip_address,
            user_agent=user_agent[:512] if user_agent else None,
        )
        self.db.add(new_refresh)
        self.db.commit()

        return TokenResponse(
            access_token=access_token,
            refresh_token=new_refresh_str,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    def logout(self, access_token_str: str) -> None:
        """
        Logout by adding access token JTI to Redis blacklist.

        Args:
            access_token_str: The access token to revoke.
        """
        try:
            payload = decode_token(access_token_str)
        except JWTError:
            return  # Invalid token, nothing to revoke

        jti = payload.get("jti")
        exp = payload.get("exp")
        if not jti or not exp:
            return

        # Add to Redis blacklist with TTL
        now = datetime.now(UTC)
        exp_dt = datetime.fromtimestamp(exp, tz=UTC)
        ttl = int((exp_dt - now).total_seconds())
        if ttl <= 0:
            return  # Already expired

        try:
            r = _get_redis()
            r.setex(f"revoked_jti:{jti}", ttl, "1")
        except Exception:
            logger.warning("Failed to add JTI to Redis blacklist")

        # Also revoke refresh tokens for this user
        user_id = payload.get("sub")
        if user_id:
            try:
                user_uuid = UUID(user_id)
                self.db.query(RefreshToken).filter(
                    RefreshToken.user_id == user_uuid,
                    RefreshToken.revoked_at.is_(None),
                ).update({"revoked_at": now})
                self.db.commit()
            except (ValueError, Exception):
                logger.warning("Failed to revoke refresh tokens")

    @staticmethod
    def is_token_revoked(jti: str) -> bool:
        """
        Check if a token JTI is in the Redis blacklist.

        Fails closed (returns True) if Redis is unavailable,
        rejecting tokens when revocation status cannot be verified.
        """
        try:
            r = _get_redis()
            return r.exists(f"revoked_jti:{jti}") > 0
        except Exception:
            logger.warning("Redis unavailable for JTI check - failing closed")
            return True

    def create_first_admin(self) -> User | None:
        """
        Create the first admin user if no users exist.

        Returns:
            Created admin user, or None if users already exist.
        """
        user_count = self.db.query(User).count()
        if user_count > 0:
            return None

        email = settings.DEFAULT_ADMIN_EMAIL
        password = settings.DEFAULT_ADMIN_PASSWORD

        if not password:
            # Generate random password
            alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
            password = "".join(secrets.choice(alphabet) for _ in range(16))

        user = User(
            email=email,
            full_name="Admin",
            hashed_password=get_password_hash(password),
            role="admin",
            password_changed_at=datetime.now(UTC),
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)

        logger.info("=" * 60)
        logger.info("FIRST ADMIN ACCOUNT CREATED")
        logger.info("  Email:    %s", email)
        logger.debug("  Password: %s", password)
        logger.info("  Default password in use — change it immediately!")
        logger.info("=" * 60)

        return user


# Custom exceptions


class AuthenticationError(Exception):
    """Raised when authentication fails."""

    pass


class AccountLockedError(Exception):
    """Raised when an account is locked due to too many failed attempts."""

    def __init__(self, message: str, remaining_seconds: int = 0):
        super().__init__(message)
        self.remaining_seconds = remaining_seconds


class PasswordPolicyError(Exception):
    """Raised when a password doesn't meet the policy requirements."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


class DuplicateEmailError(Exception):
    """Raised when attempting to register with an existing email."""

    pass
