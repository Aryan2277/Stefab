from datetime import datetime
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.base import TimestampMixin
from app.utils.time import utcnow


class DataVersion(Base):
    """Single-row counter bumped in the same transaction as every data write.

    Cache keys embed this value so a fresh import is visible to every worker
    process immediately, even before old cache entries expire.
    """

    __tablename__ = "data_version"

    id = Column(Integer, primary_key=True)
    version = Column(BigInteger, nullable=False, default=1, server_default="1")
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint("id = 1", name="ck_data_version_single_row"),
    )


class ForecastRun(Base, TimestampMixin):
    """Tracks a full multi-machine forecast recomputation (FK-compatible table)."""

    __tablename__ = "forecast_runs"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String(36), unique=True, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="queued", server_default="queued", index=True)
    trigger_source = Column(String(30), nullable=False, default="manual", server_default="manual")
    data_version = Column(BigInteger, nullable=True)
    config_hash = Column(String(64), nullable=True, index=True)
    machines_total = Column(Integer, nullable=False, default=0, server_default="0")
    machines_completed = Column(Integer, nullable=False, default=0, server_default="0")
    machines_failed = Column(Integer, nullable=False, default=0, server_default="0")
    error_details = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    requested_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    requested_by = relationship("User")


class ForecastJob(Base, TimestampMixin):
    """Required forecast-jobs interface table (mirrors forecast_runs)."""

    __tablename__ = "forecast_jobs"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String(36), unique=True, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="queued", server_default="queued", index=True)
    trigger_source = Column(String(30), nullable=False, default="manual", server_default="manual")
    data_version = Column(BigInteger, nullable=True)
    config_hash = Column(String(64), nullable=True, index=True)
    machines_total = Column(Integer, nullable=False, default=0, server_default="0")
    machines_completed = Column(Integer, nullable=False, default=0, server_default="0")
    machines_failed = Column(Integer, nullable=False, default=0, server_default="0")
    error_details = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    requested_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    requested_by = relationship("User")
