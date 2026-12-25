from datetime import datetime

from sqlalchemy import DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class UsageCount(Base):
    """How often a student has used an action this hour. See app/services/rate_limits.py."""

    __tablename__ = "usage_counts"

    # No foreign key: a student can import a job posting before their app_users row exists.
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    action: Mapped[str] = mapped_column(Text, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used: Mapped[int] = mapped_column(Integer, nullable=False)
