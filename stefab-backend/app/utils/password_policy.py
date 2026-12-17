"""Password strength policy shared by the API, scripts and tests.

Policy (Stage 4): at least 10 characters, mixing upper case, lower case and a
digit. Symbols are allowed and encouraged but not required, so existing strong
operational passwords keep working.
"""

from __future__ import annotations

MIN_LENGTH = 10
MAX_LENGTH = 128


class WeakPasswordError(ValueError):
    """Raised when a password does not meet the policy."""


def validate_password_strength(password: str) -> str:
    if not isinstance(password, str) or not password:
        raise WeakPasswordError("Password is required.")
    if len(password) < MIN_LENGTH:
        raise WeakPasswordError(f"Password must be at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        raise WeakPasswordError(f"Password must be at most {MAX_LENGTH} characters.")
    if not any(ch.islower() for ch in password):
        raise WeakPasswordError("Password must include a lower-case letter.")
    if not any(ch.isupper() for ch in password):
        raise WeakPasswordError("Password must include an upper-case letter.")
    if not any(ch.isdigit() for ch in password):
        raise WeakPasswordError("Password must include a digit.")
    if password.strip() != password:
        raise WeakPasswordError("Password must not start or end with whitespace.")
    return password
