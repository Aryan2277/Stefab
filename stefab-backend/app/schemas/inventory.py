from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.operations import ProductionDecisionSummary


class BranchStockBreakdown(BaseModel):
    """Per-branch slice of a machine line (ADMIN company-wide view only)."""

    branch_id: int
    branch_code: str
    branch_name: str
    current_stock: int
    in_production: int
    safety_stock: int
    as_of_date: date


class InventoryLevelResponse(BaseModel):
    id: int
    machine_id: int
    machine_code: str
    machine_name: str
    current_stock: int
    in_production: int
    safety_stock: int
    forecast_demand_q3: int
    lead_time_days: int
    coverage_pct: float
    status: str  # Healthy, Low, Critical
    as_of_date: date
    # Stock alert from existing safety-stock thresholds (no new formula).
    alert: Optional[str] = None  # OK | Low | Out of Stock
    # Present only for the ADMIN company-wide view, so the UI can show both
    # consolidated totals and the branch-wise split behind them.
    branch_breakdown: Optional[List[BranchStockBreakdown]] = None

    class Config:
        from_attributes = True


class InventoryUpdate(BaseModel):
    current_stock: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    in_production: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    safety_stock: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    reason: Optional[str] = Field(default=None, max_length=500)


class StockMovementResponse(BaseModel):
    id: int
    branch_id: int
    branch_code: Optional[str] = None
    branch_name: Optional[str] = None
    item_type: str
    item_id: int
    item_name: str
    movement_type: str
    quantity_delta: int
    quantity_before: int
    quantity_after: int
    reference_type: Optional[str] = None
    reference_id: Optional[str] = None
    related_branch_id: Optional[int] = None
    related_branch_code: Optional[str] = None
    reason: Optional[str] = None
    performed_by_name: Optional[str] = None
    performed_by_email: Optional[str] = None
    occurred_at: datetime

    class Config:
        from_attributes = True


class StockTransferCreate(BaseModel):
    item_type: Literal["machine", "component"]
    item_id: int = Field(ge=1)
    from_branch_id: int = Field(ge=1)
    to_branch_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=10_000_000)
    reason: Optional[str] = Field(default=None, max_length=500)


class StockTransferResponse(BaseModel):
    message: str
    out_movement: StockMovementResponse
    in_movement: StockMovementResponse


class ComponentResponse(BaseModel):
    id: int
    name: str
    unit: str
    supplier: str
    unit_cost: float
    lead_time_days: int
    current_stock: int
    avg_daily_usage: float
    days_of_supply: float
    reorder_needed: bool
    status: str  # Normal, Reorder Soon, Critical Shortage
    stock_request_status: Optional[str] = None
    stock_request_quantity: Optional[int] = None
    stock_requested_by_name: Optional[str] = None
    stock_requested_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ProductionRecommendation(BaseModel):
    machine_id: int
    machine_code: str
    machine_name: str
    category: str
    current_stock: int
    in_production: int
    safety_stock: int
    forecast_demand: int
    recommended_production: int
    coverage_pct: float
    action: str  # "Increase Production", "Maintain", "Reduce Production"
    priority: str  # "Critical", "High", "Medium", "Low"
    confidence_pct: float
    reason: str
    required_components: List[str]
    lead_time_days: int
    decision: Optional[ProductionDecisionSummary] = None
