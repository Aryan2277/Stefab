import re
from typing import Optional
from pydantic import BaseModel, field_validator
from datetime import datetime

from app.utils.password_policy import WeakPasswordError, validate_password_strength


_DISPLAY_NAME_RE = re.compile(r"^[A-Za-z]+(?:[ .'\\-][A-Za-z .\\-]*)?$")


class LoginRequest(BaseModel):
    email: str
    password: str
    # Display-only name; never used for authentication or permissions.
    display_name: Optional[str] = None

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, v):
        if v is None:
            return None
        v = v.strip()
        if not v:
            return None
        if not (2 <= len(v) <= 50):
            raise ValueError("Name must be 2-50 characters")
        if not _DISPLAY_NAME_RE.fullmatch(v):
            raise ValueError("Name may contain only letters, spaces, dots and hyphens")
        return v


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: str
    email: str
    full_name: str
    display_name: Optional[str] = None


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    display_name: Optional[str] = None
    branch_id: Optional[int] = None
    branch_name: Optional[str] = None
    branch_code: Optional[str] = None
    is_active: bool
    last_login: Optional[datetime] = None

    class Config:
        from_attributes = True


class UserCreate(BaseModel):
    email: str
    full_name: str
    password: str
    role: str
    # Required for non-ADMIN users: branch scoping needs an origin branch.
    branch_id: Optional[int] = None

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        try:
            return validate_password_strength(v)
        except WeakPasswordError as exc:
            raise ValueError(str(exc)) from exc
