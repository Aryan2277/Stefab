"""Fail-fast checks for insecure production configuration (Stage 4)."""

from __future__ import annotations

from app.config import settings

_DEFAULT_SECRET_PREFIX = "stefab_super_secret_jwt_key_2026"


def validate_security_settings() -> None:
    """Raise when a production deployment is using development defaults.

    Development/test environments keep working unchanged; a production start
    with a public JWT secret or wildcard CORS fails loudly instead of quietly
    issuing forgeable tokens.
    """
    if settings.APP_ENV.strip().lower() not in ("production", "prod"):
        return

    if settings.SECRET_KEY.startswith(_DEFAULT_SECRET_PREFIX) or len(settings.SECRET_KEY) < 32:
        raise RuntimeError(
            "SECRET_KEY is the development default or shorter than 32 characters. "
            "Set a unique SECRET_KEY before starting in production."
        )
    if "*" in settings.CORS_ORIGINS:
        raise RuntimeError(
            "CORS_ORIGINS must list explicit origins in production; '*' is not allowed."
        )
