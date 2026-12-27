import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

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
    # Of the settings sent with that key. See CreateSessionRequest.settings_hash.
    creation_hash: Mapped[str | None] = mapped_column(Text, nullable=True)


# The history list, in its own order. See app/api/sessions/history.py.
Index(
    "interview_sessions_history_idx",
    InterviewSession.user_id,
    InterviewSession.created_at.desc(),
    InterviewSession.id.desc(),
    postgresql_where=InterviewSession.status == "completed",
)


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
    # Indexed by the unique key on (session_id, turn_index), which the database has.
    session_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("interview_sessions.id"), nullable=False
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
    # Queue mode only: when a worker took this answer, when its task was last added,
    # and how often the sweep has added it again.
    scoring_claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scoring_queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scoring_requeues: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    # Loaded by a second query, so locking turns doesn't also lock these.
    follow_ups: Mapped[list["InterviewFollowUp"]] = relationship(
        lazy="selectin",
        order_by="InterviewFollowUp.sequence",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


# Lets the champion list count answers without reading them. The condition must stay
# the same as the query's, in app/api/champion/service.py.
Index(
    "interview_turns_answered_idx",
    InterviewTurn.session_id,
    InterviewTurn.created_at,
    postgresql_where=text("NULLIF(BTRIM(answer_text), '') IS NOT NULL"),
)


class InterviewFollowUp(Base):
    """A question the interviewer asked about an answer, before moving on."""

    __tablename__ = "interview_follow_ups"
    __table_args__ = (
        UniqueConstraint("turn_id", "sequence", name="interview_follow_ups_turn_id_sequence_key"),
        CheckConstraint("sequence >= 1", name="interview_follow_ups_sequence_check"),
        CheckConstraint(
            "kind IN ('probe', 'redirect')", name="interview_follow_ups_kind_check"
        ),
    )

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    turn_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("interview_turns.id", ondelete="CASCADE"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    # NULL while it is open, and blank when it was skipped.
    reply_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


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
