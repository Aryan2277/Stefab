from sqlalchemy import Column, Integer, Float, Date, DateTime, String, ForeignKey, Index, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import relationship
from app.database import Base
from app.models.base import TimestampMixin


class InventoryLevel(Base, TimestampMixin):
    """
    Inventory snapshot for finished machine units (stock, wip, safety stock).
    """
    __tablename__ = "inventory_levels"

    id = Column(Integer, primary_key=True, index=True)
    machine_id = Column(Integer, ForeignKey("machines.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    current_stock = Column(Integer, default=0, nullable=False)
    in_production = Column(Integer, default=0, nullable=False)
    safety_stock = Column(Integer, default=5, nullable=False)
    as_of_date = Column(Date, nullable=False, index=True)

    # Relationships
    machine = relationship("Machine", back_populates="inventory_levels")
    branch = relationship("Branch")

    # Composite index for fetching latest inventory snapshot per machine/branch
    __table_args__ = (
        Index("idx_inventory_machine_date", "machine_id", "as_of_date"),
        Index("idx_inventory_branch_machine_date", "branch_id", "machine_id", "as_of_date"),
    )


class Component(Base, TimestampMixin):
    """
    Raw material / component item required for building machines (e.g. Electric Motors, Steel Sheets).
    """
    __tablename__ = "components"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), unique=True, nullable=False, index=True)
    unit = Column(String(20), default="units", nullable=False)
    supplier = Column(String(150), nullable=False)
    unit_cost = Column(Float, nullable=False)
    lead_time_days = Column(Integer, default=14, nullable=False)
    avg_daily_usage = Column(Float, default=1.0, nullable=False)

    # Relationships
    bom_items = relationship("BOMItem", back_populates="component")
    stock_levels = relationship("ComponentStock", back_populates="component")


class BOMItem(Base, TimestampMixin):
    """
    Bill of Materials: links machines to components with required quantity per finished unit.
    """
    __tablename__ = "bom_items"

    id = Column(Integer, primary_key=True, index=True)
    machine_id = Column(Integer, ForeignKey("machines.id", ondelete="CASCADE"), nullable=False, index=True)
    component_id = Column(Integer, ForeignKey("components.id", ondelete="CASCADE"), nullable=False, index=True)
    qty_per_unit = Column(Integer, default=1, nullable=False)

    # Relationships
    machine = relationship("Machine", back_populates="bom_items")
    component = relationship("Component", back_populates="bom_items")

    __table_args__ = (
        UniqueConstraint("machine_id", "component_id", name="uq_bom_machine_component"),
    )


class ComponentStock(Base, TimestampMixin):
    """
    Current stock level for a component.
    """
    __tablename__ = "component_stock"

    id = Column(Integer, primary_key=True, index=True)
    component_id = Column(Integer, ForeignKey("components.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    current_stock = Column(Integer, default=0, nullable=False)
    as_of_date = Column(Date, nullable=False, index=True)

    # Relationships
    component = relationship("Component", back_populates="stock_levels")
    branch = relationship("Branch")

    __table_args__ = (
        Index("idx_component_stock_date", "component_id", "as_of_date"),
        Index("idx_component_stock_branch_date", "branch_id", "component_id", "as_of_date"),
    )


class StockMovement(Base, TimestampMixin):
    """
    Append-only ledger of machine/component stock changes and branch transfers.
    Transfers are recorded as two rows (transfer_out + transfer_in) in the same transaction.
    """

    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True)
    item_type = Column(String(20), nullable=False)  # "machine" | "component"
    item_id = Column(Integer, nullable=False, index=True)
    movement_type = Column(String(30), nullable=False)  # adjustment, transfer_out, transfer_in, import, correction
    quantity_delta = Column(Integer, nullable=False)
    quantity_before = Column(Integer, nullable=False)
    quantity_after = Column(Integer, nullable=False)
    reference_type = Column(String(50), nullable=True)
    reference_id = Column(String(100), nullable=True)
    related_branch_id = Column(Integer, ForeignKey("branches.id", ondelete="SET NULL"), nullable=True)
    reason = Column(String(500), nullable=True)
    performed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    performed_by_email = Column(String(255), nullable=True)
    performed_by_name = Column(String(150), nullable=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False, index=True)

    branch = relationship("Branch", foreign_keys=[branch_id])
    related_branch = relationship("Branch", foreign_keys=[related_branch_id])
    performed_by = relationship("User", foreign_keys=[performed_by_user_id])

    __table_args__ = (
        Index("idx_stock_movements_branch_item", "branch_id", "item_type", "item_id", "occurred_at"),
        Index("idx_stock_movements_occurred", "occurred_at"),
        CheckConstraint("quantity_after >= 0", name="ck_stock_movements_after_non_negative"),
    )
