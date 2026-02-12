"""Tests for security module - password hashing and JWT tokens."""

import time
import uuid
from datetime import timedelta

import pytest
from jose import JWTError, jwt

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_password_hash,
    verify_password,
)


class TestPasswordHashing:
    """Tests for PBKDF2-SHA256 password hashing."""

    def test_password_hash_roundtrip(self):
        """Hash and verify returns True for correct password."""
        password = "SecureP@ssword123!"
        hashed = get_password_hash(password)
        assert verify_password(password, hashed)

    def test_password_hash_wrong(self):
        """Verify returns False for wrong password."""
        hashed = get_password_hash("correct_password")
        assert not verify_password("wrong_password", hashed)

    def test_pbkdf2_format(self):
        """Hash string starts with PBKDF2-SHA256 identifier."""
        hashed = get_password_hash("test_password")
        assert hashed.startswith("$pbkdf2-sha256$")

    def test_600k_iterations(self):
        """Hash contains 600000 iteration count."""
        hashed = get_password_hash("test_password")
        # Format: $pbkdf2-sha256$600000$...
        parts = hashed.split("$")
        assert parts[2] == "pbkdf2-sha256"
        assert parts[3] == "600000"

    def test_different_passwords_different_hashes(self):
        """Different passwords produce different hashes."""
        hash1 = get_password_hash("password1")
        hash2 = get_password_hash("password2")
        assert hash1 != hash2

    def test_same_password_different_salts(self):
        """Same password hashed twice produces different hashes (random salt)."""
        password = "same_password"
        hash1 = get_password_hash(password)
        hash2 = get_password_hash(password)
        assert hash1 != hash2
        # But both verify correctly
        assert verify_password(password, hash1)
        assert verify_password(password, hash2)

    def test_empty_password_hashes(self):
        """Empty string can be hashed and verified."""
        hashed = get_password_hash("")
        assert verify_password("", hashed)
        assert not verify_password("notempty", hashed)

    def test_unicode_password(self):
        """Unicode characters in passwords hash and verify correctly."""
        password = "P@ssw0rd!!"
        hashed = get_password_hash(password)
        assert verify_password(password, hashed)

    def test_long_password(self):
        """Very long passwords hash and verify correctly."""
        password = "A" * 1000 + "!1a"
        hashed = get_password_hash(password)
        assert verify_password(password, hashed)


class TestJWTTokens:
    """Tests for JWT token creation and decoding."""

    def test_access_token_valid(self):
        """Create and decode access token succeeds with correct claims."""
        user_id = str(uuid.uuid4())
        token = create_access_token(user_id, "user")
        decoded = decode_token(token)

        assert decoded["sub"] == user_id
        assert decoded["role"] == "user"
        assert decoded["type"] == "access"
        assert "jti" in decoded
        assert "iat" in decoded
        assert "exp" in decoded

    def test_access_token_admin_role(self):
        """Access token includes admin role when specified."""
        token = create_access_token(str(uuid.uuid4()), "admin")
        decoded = decode_token(token)
        assert decoded["role"] == "admin"

    def test_access_token_expired(self):
        """Token with past expiry raises exception on decode."""
        token = create_access_token(
            str(uuid.uuid4()),
            expires_delta=timedelta(seconds=-1),
        )
        with pytest.raises(JWTError):
            decode_token(token)

    def test_access_token_custom_expiry(self):
        """Token with custom expiry delta works."""
        token = create_access_token(
            str(uuid.uuid4()),
            expires_delta=timedelta(hours=2),
        )
        decoded = decode_token(token)
        assert decoded["type"] == "access"

    def test_access_token_default_expiry(self):
        """Access token default expiry matches config."""
        token = create_access_token(str(uuid.uuid4()))
        decoded = decode_token(token)
        # exp - iat should be approximately JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
        expected_seconds = settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
        actual_seconds = decoded["exp"] - decoded["iat"]
        assert abs(actual_seconds - expected_seconds) < 5

    def test_refresh_token_has_jti(self):
        """Refresh token returns valid UUID as JTI."""
        token_str, jti = create_refresh_token(str(uuid.uuid4()))
        # Validate JTI is a valid UUID
        uuid.UUID(jti)
        decoded = decode_token(token_str)
        assert decoded["jti"] == jti

    def test_refresh_token_default_expiry(self):
        """Refresh token default expiry matches config."""
        token_str, _ = create_refresh_token(str(uuid.uuid4()))
        decoded = decode_token(token_str)
        expected_seconds = settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400
        actual_seconds = decoded["exp"] - decoded["iat"]
        assert abs(actual_seconds - expected_seconds) < 5

    def test_token_type_claims(self):
        """Access has type=access, refresh has type=refresh."""
        access = create_access_token(str(uuid.uuid4()))
        refresh_str, _ = create_refresh_token(str(uuid.uuid4()))

        assert decode_token(access)["type"] == "access"
        assert decode_token(refresh_str)["type"] == "refresh"

    def test_invalid_token_raises(self):
        """Decoding garbage token raises JWTError."""
        with pytest.raises(JWTError):
            decode_token("not.a.valid.token")

    def test_wrong_secret_raises(self):
        """Token signed with different secret fails to decode."""
        token = jwt.encode(
            {"sub": "test", "type": "access"},
            "wrong-secret",
            algorithm="HS256",
        )
        with pytest.raises(JWTError):
            decode_token(token)

    def test_each_token_has_unique_jti(self):
        """Every token gets a unique JTI."""
        user_id = str(uuid.uuid4())
        tokens = [create_access_token(user_id) for _ in range(5)]
        jtis = [decode_token(t)["jti"] for t in tokens]
        assert len(set(jtis)) == 5

    def test_refresh_token_includes_role(self):
        """Refresh token includes the user role."""
        token_str, _ = create_refresh_token(str(uuid.uuid4()), "admin")
        decoded = decode_token(token_str)
        assert decoded["role"] == "admin"

    def test_access_token_subject_preserved(self):
        """Subject (user ID) survives encode/decode roundtrip."""
        user_id = str(uuid.uuid4())
        token = create_access_token(user_id, "user")
        decoded = decode_token(token)
        assert decoded["sub"] == user_id

    def test_tampered_token_rejected(self):
        """Modifying token payload invalidates signature."""
        token = create_access_token(str(uuid.uuid4()))
        # Split JWT, modify payload, reassemble
        header, payload, signature = token.split(".")
        # Modify payload by appending a character
        tampered = f"{header}.{payload}x.{signature}"
        with pytest.raises(JWTError):
            decode_token(tampered)

    def test_algorithm_matches_config(self):
        """Token uses the algorithm specified in settings."""
        token = create_access_token(str(uuid.uuid4()))
        # Decode without verification to inspect header
        header = jwt.get_unverified_header(token)
        assert header["alg"] == settings.JWT_ALGORITHM
