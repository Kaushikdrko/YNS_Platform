import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InterviewSession(Base):
    __tablename__ = "interview_sessions"
    __table_args__ = (
        CheckConstraint(
            "session_type = ANY (ARRAY['behavioral'::text, 'technical'::text, 'mixed'::text])",
            name="interview_sessions_session_type_check",
        ),
        CheckConstraint(
            "status = ANY (ARRAY['in_progress'::text, 'completed'::text, 'abandoned'::text])",
            name="interview_sessions_status_check",
        ),
        UniqueConstraint(
            "user_id", "creation_key", name="interview_sessions_user_id_creation_key_key"
        ),
    )

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("app_users.id"), nullable=False, index=True
    )
    session_type: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    session_plan: Mapped[dict] = mapped_column(JSONB, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # The caller's Idempotency-Key, so that a repeated request finds this session.
    creation_key: Mapped[str | None] = mapped_column(Text, nullable=True)


class InterviewTurn(Base):
    __tablename__ = "interview_turns"
    __table_args__ = (
        CheckConstraint("answer_version >= 1", name="interview_turns_answer_version_check"),
        CheckConstraint(
            "evaluation_status IN ('not_needed', 'pending', 'scored', 'failed')",
            name="interview_turns_evaluation_status_check",
        ),
    )

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    session_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("interview_sessions.id"), nullable=False, index=True
    )
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[dict] = mapped_column(JSONB, nullable=False)
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Without none_as_null, assigning None stores the JSON value null.
    evaluation: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Goes up with every edit, so a score or a tab working from older text is noticed.
    answer_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )
    evaluation_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'pending'")
    )
    # Which prompt version and model wrote ``evaluation``, and for which answer
    # version. It describes the current evaluation only if the versions match.
    evaluation_source: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)


class SessionReport(Base):
    __tablename__ = "session_reports"
    __table_args__ = (
        CheckConstraint("overall >= 1 AND overall <= 5", name="session_reports_overall_check"),
    )

    session_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("interview_sessions.id"), primary_key=True
    )
    overall: Mapped[int] = mapped_column(Integer, nullable=False)
    category_breakdown: Mapped[list] = mapped_column(JSONB, nullable=False)
    strengths: Mapped[list] = mapped_column(JSONB, nullable=False)
    growth_areas: Mapped[list] = mapped_column(JSONB, nullable=False)
    recommended_next_steps: Mapped[list] = mapped_column(JSONB, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Indexes of answers that could not be scored, so the report does not cover them.
    unscored_turns: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'")
    )
