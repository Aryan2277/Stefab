from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class BranchBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    location: str = Field(..., min_length=2, max_length=150)
    code: str = Field(..., min_length=2, max_length=20)
    is_active: bool = True


class BranchCreate(BranchBase):
    pass


class BranchUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    location: Optional[str] = Field(None, min_length=2, max_length=150)
    code: Optional[str] = Field(None, min_length=2, max_length=20)
    is_active: Optional[bool] = None


class BranchResponse(BaseModel):
    id: int
    name: str
    location: str
    code: str
    is_active: bool
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class UserBranchAssignment(BaseModel):
    branch_id: Optional[int] = None
