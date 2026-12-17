from typing import Optional
from pydantic import BaseModel


class CategoryResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None

    class Config:
        from_attributes = True


class MachineResponse(BaseModel):
    id: int
    model_code: str
    name: str
    category_id: int
    category_name: Optional[str] = None
    capacity: str
    unit_price: float
    production_cost: float
    lead_time_days: int
    color_hex: str
    is_active: bool

    class Config:
        from_attributes = True


class MachineCreate(BaseModel):
    model_code: str
    name: str
    category_id: int
    capacity: str
    unit_price: float
    production_cost: float
    lead_time_days: int = 21
    color_hex: str = "#0F4C81"
    is_active: bool = True


class MachineUpdate(BaseModel):
    name: Optional[str] = None
    category_id: Optional[int] = None
    capacity: Optional[str] = None
    unit_price: Optional[float] = None
    production_cost: Optional[float] = None
    lead_time_days: Optional[int] = None
    color_hex: Optional[str] = None
    is_active: Optional[bool] = None
