"""
Password Policy Enforcement (FedRAMP IA-5 Compliant)

Validates passwords against configurable complexity requirements.
"""

import re
from dataclasses import dataclass, field


@dataclass
class PasswordValidationResult:
    """Result of password validation."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)


def validate_password(
    password: str,
    *,
    min_length: int = 12,
    require_uppercase: bool = True,
    require_lowercase: bool = True,
    require_digit: bool = True,
    require_special: bool = True,
    email: str | None = None,
) -> PasswordValidationResult:
    """
    Validate a password against policy requirements.

    Args:
        password: The password to validate.
        min_length: Minimum password length.
        require_uppercase: Require at least one uppercase letter.
        require_lowercase: Require at least one lowercase letter.
        require_digit: Require at least one digit.
        require_special: Require at least one special character.
        email: Optional email to check password doesn't contain username.

    Returns:
        PasswordValidationResult with is_valid flag and list of errors.
    """
    errors: list[str] = []

    if len(password) < min_length:
        errors.append(f"Password must be at least {min_length} characters long")

    if require_uppercase and not re.search(r"[A-Z]", password):
        errors.append("Password must contain at least one uppercase letter")

    if require_lowercase and not re.search(r"[a-z]", password):
        errors.append("Password must contain at least one lowercase letter")

    if require_digit and not re.search(r"\d", password):
        errors.append("Password must contain at least one digit")

    if require_special and not re.search(r"[!@#$%^&*()_+\-=\[\]{}|;':\",./<>?`~\\]", password):
        errors.append("Password must contain at least one special character")

    if email:
        username = email.split("@")[0].lower()
        if len(username) >= 3 and username in password.lower():
            errors.append("Password must not contain your email username")

    return PasswordValidationResult(is_valid=len(errors) == 0, errors=errors)
