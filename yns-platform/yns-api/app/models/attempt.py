import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InterviewAttempt(Base):
    """One immutable revision of a saved main answer."""

    __tablename__ = "interview_attempts"
    __table_args__ = (
        UniqueConstraint("turn_id", name="interview_attempts_turn_id_key"),
        CheckConstraint(
            "evaluation_status IN ('pending', 'scored', 'failed')",
            name="interview_attempts_evaluation_status_check",
        ),
    )

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    turn_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("interview_turns.id", ondelete="CASCADE"), nullable=False
    )
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    evaluation_status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    evaluation: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    evaluation_source: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    scoring_claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # As on InterviewTurn.
    scoring_queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scoring_requeues: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
