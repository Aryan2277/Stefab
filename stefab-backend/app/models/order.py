from sqlalchemy import Column, Integer, Float, Date, String, ForeignKey, Index
from sqlalchemy.orm import relationship
from app.database import Base
from app.models.base import TimestampMixin


class Order(Base, TimestampMixin):
    """
    Sales order record representing real demand transactions.
    """
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    # Foreign keys
    machine_id = Column(Integer, ForeignKey("machines.id", ondelete="RESTRICT"), nullable=False, index=True)
    region_id = Column(Integer, ForeignKey("regions.id", ondelete="RESTRICT"), nullable=False, index=True)
    segment_id = Column(Integer, ForeignKey("customer_segments.id", ondelete="RESTRICT"), nullable=False, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)

    order_date = Column(Date, nullable=False, index=True)
    quantity = Column(Integer, nullable=False)
    unit_price_at_sale = Column(Float, nullable=False)
    status = Column(String(50), default="confirmed", nullable=False)  # pending, confirmed, delivered, cancelled

    # Relationships
    machine = relationship("Machine", back_populates="orders")
    region = relationship("Region", back_populates="orders")
    customer_segment = relationship("CustomerSegment", back_populates="orders")
    branch = relationship("Branch")

    # Composite indexes for scalable queries:
    # 1. idx_orders_machine_date: Essential for time-series aggregation & Prophet training per machine
    # 2. idx_orders_region_date: Essential for regional demand trends over time
    # 3. idx_orders_segment_date: Essential for segment growth analytics
    # 4. idx_orders_branch_date: Essential for branch-scoped sales views
    __table_args__ = (
        Index("idx_orders_machine_date", "machine_id", "order_date"),
        Index("idx_orders_region_date", "region_id", "order_date"),
        Index("idx_orders_segment_date", "segment_id", "order_date"),
        Index("idx_orders_branch_date", "branch_id", "order_date"),
    )
