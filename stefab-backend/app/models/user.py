from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.base import TimestampMixin


class UserRole:
    ADMIN = "admin"
    PRODUCTION_MANAGER = "production_manager"
    PROCUREMENT = "procurement"
    SALES = "sales"

    ALL = [ADMIN, PRODUCTION_MANAGER, PROCUREMENT, SALES]


class User(Base, TimestampMixin):
    """
    Authenticated user model with Role-Based Access Control.
    """

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(150), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(50), default=UserRole.SALES, nullable=False, index=True)
    branch_id = Column(
        Integer,
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    is_active = Column(Boolean, default=True, nullable=False)
    last_login = Column(DateTime(timezone=True), nullable=True)

    branch = relationship("Branch", back_populates="users")
