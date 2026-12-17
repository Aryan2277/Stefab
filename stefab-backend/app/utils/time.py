"""Timezone helpers.

All timestamps are stored in UTC.  The UI renders them in the browser's
locale (the company machines run in IST), and helpers here make the intended
timezone explicit at the API boundary.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from app.config import settings

UTC = timezone.utc
IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def utcnow() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def ensure_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Normalise a datetime to aware UTC (naive values are assumed UTC)."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def business_timezone() -> timezone:
    """Timezone used for business-day calculations (IST by default)."""
    try:
        return ZoneInfo(settings.APP_TIMEZONE)
    except Exception:
        return IST


def business_now() -> datetime:
    return datetime.now(business_timezone())


def business_today() -> date:
    return business_now().date()


def to_ist(value: Optional[datetime]) -> Optional[datetime]:
    """Convert a UTC datetime to IST for display-only purposes."""
    normalised = ensure_utc(value)
    return normalised.astimezone(IST) if normalised else None
