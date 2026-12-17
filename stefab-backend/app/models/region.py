from sqlalchemy import Column, Integer, String, Float
from sqlalchemy.orm import relationship
from app.database import Base
from app.models.base import TimestampMixin


class Region(Base, TimestampMixin):
    """
    Sales geography / territory for Stefab machines (e.g., North India, South India, Export).
    """
    __tablename__ = "regions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    short_name = Column(String(50), nullable=True)
    country = Column(String(100), default="India", nullable=False)
    market_weight = Column(Float, default=0.20, nullable=False)  # Share of total market demand
    historical_growth_pct = Column(Float, default=10.0, nullable=False)

    # Relationships
    orders = relationship("Order", back_populates="region")
