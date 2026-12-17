from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.base import TimestampMixin
from app.utils.time import utcnow


class ForecastResult(Base, TimestampMixin):
    """
    Persisted machine learning forecast outputs per machine and future month.
    """

    __tablename__ = "forecast_results"

    id = Column(Integer, primary_key=True, index=True)
    machine_id = Column(Integer, ForeignKey("machines.id", ondelete="CASCADE"), nullable=False, index=True)
    forecast_month = Column(Date, nullable=False, index=True)
    predicted_qty = Column(Integer, nullable=False)
    lower_bound = Column(Integer, nullable=False)
    upper_bound = Column(Integer, nullable=False)
    model_used = Column(String(50), default="Prophet", nullable=False)  # Prophet, Random Forest, etc.
    mape_score = Column(Float, nullable=False)  # Mean Absolute Percentage Error
    confidence_pct = Column(Float, nullable=False, default=94.2)
    generated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    # Version of the input data this forecast was trained on. Dashboards use it
    # to flag results as stale while a post-import recompute is running.
    data_version = Column(BigInteger, nullable=False, default=0, server_default="0")
    # Optional link to the background recomputation that produced the row.
    run_id = Column(
        Integer,
        ForeignKey("forecast_runs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Relationships
    machine = relationship("Machine", back_populates="forecast_results")
    run = relationship("ForecastRun")

    # Composite index for querying the latest forecast series for a machine
    __table_args__ = (
        Index("idx_forecast_machine_month", "machine_id", "forecast_month"),
    )
