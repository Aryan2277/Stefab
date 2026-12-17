from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, text
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.base import TimestampMixin
from app.utils.time import utcnow


class ProductionDecision(Base, TimestampMixin):
    """A Production Manager's decision on a machine production recommendation."""

    __tablename__ = "production_decisions"

    id = Column(Integer, primary_key=True, index=True)
    machine_id = Column(
        Integer,
        ForeignKey("machines.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id = Column(Integer, ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    recommended_qty = Column(Integer, nullable=False)
    decided_qty = Column(Integer, nullable=False, default=0, server_default=text("0"))
    status = Column(String(20), nullable=False, index=True)  # ACCEPTED / REJECTED
    decided_by_email = Column(String(150), nullable=False)
    decided_by_name = Column(String(150), nullable=False)
    decided_at = Column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=text("now()"),
        nullable=False,
        index=True,
    )

    machine = relationship("Machine")
    branch = relationship("Branch")

    __table_args__ = (
        CheckConstraint(
            "status IN ('ACCEPTED', 'REJECTED')",
            name="ck_production_decisions_status",
        ),
    )


class StockRequest(Base, TimestampMixin):
    """A Production Manager's request to increase/reorder a component."""

    __tablename__ = "stock_requests"

    id = Column(Integer, primary_key=True, index=True)
    component_id = Column(
        Integer,
        ForeignKey("components.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id = Column(Integer, ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    quantity = Column(Integer, nullable=False)
    status = Column(
        String(20), default="REQUESTED", server_default="REQUESTED", nullable=False, index=True
    )
    requested_by_email = Column(String(150), nullable=False)
    requested_by_name = Column(String(150), nullable=False)
    requested_at = Column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=text("now()"),
        nullable=False,
        index=True,
    )

    component = relationship("Component")
    branch = relationship("Branch")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_stock_requests_quantity_positive"),
    )
