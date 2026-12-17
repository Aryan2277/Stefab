from sqlalchemy import Column, DateTime, Integer, String

from app.database import Base
from app.models.base import TimestampMixin


class LoginAttempt(Base, TimestampMixin):
    """Per-email failed-login counter used for temporary lockouts.

    Rows are created for unknown emails too, so a locked account and an unknown
    account behave identically (no user enumeration through lockout responses).
    """

    __tablename__ = "login_attempts"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(150), unique=True, nullable=False, index=True)
    failed_count = Column(Integer, default=0, nullable=False)
    last_failed_at = Column(DateTime(timezone=True), nullable=True)
    locked_until = Column(DateTime(timezone=True), nullable=True, index=True)
