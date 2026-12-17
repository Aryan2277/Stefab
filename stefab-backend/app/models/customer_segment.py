from sqlalchemy import Column, Integer, String, Float
from sqlalchemy.orm import relationship
from app.database import Base
from app.models.base import TimestampMixin


class CustomerSegment(Base, TimestampMixin):
    """
    Industry customer segment (e.g., Hotels & Hospitality, Hospitals, Commercial Laundries).
    """
    __tablename__ = "customer_segments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    growth_pct = Column(Float, default=12.0, nullable=False)
    market_weight = Column(Float, default=0.20, nullable=False)
    color_hex = Column(String(20), default="#0F4C81", nullable=False)

    # Relationships
    orders = relationship("Order", back_populates="customer_segment")
