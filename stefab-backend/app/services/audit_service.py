"""Central audit-trail writer.

Every privileged action goes through :func:`record_audit` so the trail has a
consistent shape (actor, branch, outcome, request id, before/after values) and
so secrets can never reach the database.
"""

from __future__ import annotations

import json
from typing import Any, Mapping, Optional

from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.user import User
from app.utils.request_context import request_id_var

__all__ = ["record_audit", "sanitize", "request_id_var"]

# Keys that must never be persisted, even if a caller passes them by mistake.
_SENSITIVE_KEY_HINTS = (
    "password",
    "hashed_password",
    "secret",
    "token",
    "authorization",
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "private_key",
)
_MAX_TEXT = 4000


def sanitize(payload: Any) -> Any:
    """Recursively drop sensitive keys and bound the size of audit payloads."""
    if isinstance(payload, Mapping):
        cleaned = {}
        for key, value in payload.items():
            if any(hint in str(key).lower() for hint in _SENSITIVE_KEY_HINTS):
                cleaned[key] = "[redacted]"
            else:
                cleaned[key] = sanitize(value)
        return cleaned
    if isinstance(payload, (list, tuple)):
        return [sanitize(item) for item in payload]
    if isinstance(payload, str) and len(payload) > _MAX_TEXT:
        return payload[:_MAX_TEXT] + "...[truncated]"
    return payload


def _json(payload: Any) -> Optional[str]:
    if payload is None:
        return None
    return json.dumps(sanitize(payload), default=str, sort_keys=True)


def record_audit(
    db: Session,
    *,
    action: str,
    resource: str,
    user: Optional[User] = None,
    branch_id: Optional[int] = None,
    result: str = "success",
    details: Optional[str] = None,
    previous: Any = None,
    new: Any = None,
    ip_address: Optional[str] = None,
    request_id: Optional[str] = None,
    commit: bool = False,
) -> AuditLog:
    """Add one audit row (caller owns the transaction unless ``commit=True``)."""
    entry = AuditLog(
        user_id=getattr(user, "id", None),
        branch_id=branch_id if branch_id is not None else getattr(user, "branch_id", None),
        action=str(action)[:100],
        resource=str(resource)[:150],
        result=str(result)[:20],
        details=sanitize(details) if details else None,
        previous_value=_json(previous),
        new_value=_json(new),
        ip_address=ip_address,
        request_id=request_id or request_id_var.get(),
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry
