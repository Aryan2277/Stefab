from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import relationship
from app.database import Base
from app.models.base import TimestampMixin


class Category(Base, TimestampMixin):
    """
    Industrial laundry machinery category (e.g., Washer Extractors, Dryers, Ironers).
    """
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(String(255), nullable=True)

    # Relationships
    machines = relationship("Machine", back_populates="category", cascade="all, delete-orphan")
