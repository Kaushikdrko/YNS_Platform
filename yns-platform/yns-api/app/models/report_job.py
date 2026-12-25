from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReportJob(Base):
    """A report the worker should write. An older report may have no job."""

    __tablename__ = "report_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'ready', 'failed')", name="report_jobs_status_check"
        ),
    )

    session_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("interview_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    # When a worker took the job. Cleared when it finishes or gives the job back.
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # How often the sweep has queued it again.
    requeues: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    # Set only when ``failed``.
    error_code: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
