"""Tests for password policy validation."""

from app.core.password_policy import validate_password


class TestPasswordPolicy:
    """Tests for password validation rules."""

    def test_valid_password(self):
        """Compliant password passes validation."""
        result = validate_password("SecureP@ss123!")
        assert result.is_valid
        assert result.errors == []

    def test_too_short(self):
        """Password shorter than minimum fails."""
        result = validate_password("Short1!a")
        assert not result.is_valid
        assert any("at least" in e for e in result.errors)

    def test_no_uppercase(self):
        """Password without uppercase letter fails."""
        result = validate_password("nouppercase123!@")
        assert not result.is_valid
        assert any("uppercase" in e for e in result.errors)

    def test_no_lowercase(self):
        """Password without lowercase letter fails."""
        result = validate_password("NOLOWERCASE123!@")
        assert not result.is_valid
        assert any("lowercase" in e for e in result.errors)

    def test_no_digit(self):
        """Password without digit fails."""
        result = validate_password("NoDigitsHere!@#$")
        assert not result.is_valid
        assert any("digit" in e for e in result.errors)

    def test_no_special(self):
        """Password without special character fails."""
        result = validate_password("NoSpecialChar123")
        assert not result.is_valid
        assert any("special" in e for e in result.errors)

    def test_contains_email(self):
        """Password containing email username fails."""
        result = validate_password(
            "johndoeSecure1!",
            email="johndoe@example.com",
        )
        assert not result.is_valid
        assert any("email" in e.lower() for e in result.errors)

    def test_email_check_case_insensitive(self):
        """Email username check is case-insensitive."""
        result = validate_password(
            "TestUserSecure1!",
            email="testuser@example.com",
        )
        assert not result.is_valid

    def test_short_email_username_skipped(self):
        """Email usernames under 3 chars are not checked."""
        result = validate_password(
            "abSecurePass123!",
            email="ab@example.com",
        )
        assert result.is_valid

    def test_custom_min_length(self):
        """Custom minimum length is respected."""
        result = validate_password("Ab1!", min_length=4)
        assert result.is_valid

    def test_disabled_requirements(self):
        """Disabled requirements are skipped."""
        result = validate_password(
            "simple",
            min_length=4,
            require_uppercase=False,
            require_lowercase=False,
            require_digit=False,
            require_special=False,
        )
        assert result.is_valid

    def test_multiple_errors(self):
        """Multiple failures are all reported."""
        result = validate_password("ab")
        assert not result.is_valid
        assert len(result.errors) >= 3  # too short + no upper + no digit + no special
