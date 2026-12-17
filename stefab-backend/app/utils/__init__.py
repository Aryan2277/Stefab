"""Utility helpers.

Imports are lazy so that ``app.utils.time`` can be imported by model modules
without triggering the auth/model import cycle.
"""

__all__ = [
    "hash_password",
    "verify_password",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "get_current_user",
    "require_role",
]


def __getattr__(name):
    if name in __all__:
        from app.utils import auth

        return getattr(auth, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
