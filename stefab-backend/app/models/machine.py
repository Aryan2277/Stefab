from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base
from app.models.base import TimestampMixin


class Machine(Base, TimestampMixin):
    """
    Stefab machine product model (e.g., AXS15 Washer Extractor, D50 Industrial Dryer).
    """
    __tablename__ = "machines"

    id = Column(Integer, primary_key=True, index=True)
    # model_code is indexed for fast lookup during CSV imports, orders, and forecasts
    model_code = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String(150), nullable=False)
    # category_id foreign key indexed for category aggregation
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True)
    capacity = Column(String(50), nullable=False)
    unit_price = Column(Float, nullable=False)
    production_cost = Column(Float, nullable=False)
    lead_time_days = Column(Integer, nullable=False, default=21)
    color_hex = Column(String(20), default="#0F4C81", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    # Relationships
    category = relationship("Category", back_populates="machines")
    orders = relationship("Order", back_populates="machine")
    inventory_levels = relationship("InventoryLevel", back_populates="machine")
    forecast_results = relationship("ForecastResult", back_populates="machine")
    bom_items = relationship("BOMItem", back_populates="machine")
