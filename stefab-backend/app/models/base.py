from sqlalchemy import Column, DateTime, func

from app.utils.time import utcnow


class TimestampMixin:
    """
    Mixin providing timezone-aware created_at and updated_at timestamps.

    Values are always written in UTC; the API serialises them with an explicit
    offset so clients can render them in IST without ambiguity.
    """

    created_at = Column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        server_default=func.now(),
        nullable=False,
    )
