from typing import Optional, List
from datetime import date
from pydantic import BaseModel, Field


class OrderCreate(BaseModel):
    machine_id: int
    region_id: int
    segment_id: int
    order_date: date
    quantity: int = Field(gt=0, description="Quantity must be greater than 0")
    unit_price_at_sale: float = Field(gt=0)
    status: str = "confirmed"


class OrderResponse(BaseModel):
    id: int
    machine_id: int
    machine_code: Optional[str] = None
    machine_name: Optional[str] = None
    region_id: int
    region_name: Optional[str] = None
    segment_id: int
    segment_name: Optional[str] = None
    branch_id: Optional[int] = None
    branch_name: Optional[str] = None
    branch_code: Optional[str] = None
    order_date: date
    quantity: int
    unit_price_at_sale: float
    status: str

    class Config:
        from_attributes = True


class RegionalSummary(BaseModel):
    region_id: int
    region: str
    short_name: str
    weight: float
    total_orders: int
    total_units: int
    revenue: float
    growth_pct: float
    top_segment: str
    forecast_demand: int


class SegmentSummary(BaseModel):
    segment_id: int
    name: str
    total_units: int
    revenue: float
    growth_pct: float
    color: str


class MonthlySalesPoint(BaseModel):
    month: str
    total: int
    values: dict  # machine_id / machine_code -> quantity
