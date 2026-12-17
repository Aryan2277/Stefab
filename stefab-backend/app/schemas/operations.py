from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


DecisionStatus = Literal["ACCEPTED", "REJECTED"]


class ProductionDecisionCreate(BaseModel):
    machine_id: int = Field(ge=1)
    status: DecisionStatus
    decided_qty: Optional[int] = Field(default=None, ge=0, le=1_000_000)


class ProductionDecisionSummary(BaseModel):
    id: int
    status: str
    recommended_qty: int
    decided_qty: int
    decided_by_email: str
    decided_by_name: str
    decided_at: datetime

    class Config:
        from_attributes = True


class ProductionDecisionResponse(ProductionDecisionSummary):
    machine_id: int


class StockRequestCreate(BaseModel):
    component_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=1_000_000)


class StockRequestResponse(BaseModel):
    id: int
    component_id: int
    component_name: str
    quantity: int
    status: str
    requested_by_email: str
    requested_by_name: str
    requested_at: datetime

    class Config:
        from_attributes = True


class ComponentEdit(BaseModel):
    supplier: Optional[str] = Field(default=None, min_length=2, max_length=150)
    lead_time_days: Optional[int] = Field(default=None, ge=1, le=365)
    current_stock: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    reason: Optional[str] = Field(default=None, max_length=500)


class ActivityLogItem(BaseModel):
    id: str
    activity_type: str
    action: str
    description: str
    status: Optional[str] = None
    # Stage 3: outcome and provenance so the History page can filter/render them.
    result: Optional[str] = None
    branch_code: Optional[str] = None
    request_id: Optional[str] = None
    quantity: Optional[int] = None
    machine: Optional[str] = None
    component: Optional[str] = None
    user_name: Optional[str] = None
    user_email: Optional[str] = None
    occurred_at: datetime
