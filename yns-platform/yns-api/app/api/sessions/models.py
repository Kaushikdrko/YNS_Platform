import hashlib
import json
from datetime import datetime
from typing import ClassVar, Literal

from pydantic import BaseModel, Field, model_validator

from app.core.assistants.quotes import check_evaluation_quotes
from app.core.schemas.evaluation import TurnEvaluation
from app.core.schemas.session import FollowUp, PlannedQuestion, SessionPlan, SessionType


class CreateSessionRequest(BaseModel):
    session_type: SessionType
    use_job_posting: bool = True
    job_posting_id: str | None = None

    # Raise when a field's meaning or default changes. Hashes from another version
    # are not compared.
    HASH_VERSION: ClassVar[str] = "1"

    def settings_hash(self) -> str:
        """``version:sha256`` of the settings, to tell one request from another.

        Fields left at their default are left out, so a field added later with a
        default doesn't change the hash of an older request.
        """
        settings = json.dumps(
            self.model_dump(mode="json", exclude_defaults=True),
            sort_keys=True,
            separators=(",", ":"),
        )
        return f"{self.HASH_VERSION}:{hashlib.sha256(settings.encode()).hexdigest()}"


class CreateSessionResponse(BaseModel):
    session_id: str
    session_plan: SessionPlan


class AnswerSubmission(BaseModel):
    model_config = {"extra": "forbid"}

    turn_index: int
    # Blank means the question was skipped.
    answer_text: str
    # The last version the browser saw, or 0 if nothing was saved yet.
    base_version: int = Field(ge=0)


class NextStepRequest(BaseModel):
    model_config = {"extra": "forbid"}

    # The version of the answer the browser saved.
    answer_version: int = Field(ge=1)


class FollowUpReply(BaseModel):
    model_config = {"extra": "forbid"}

    # Blank means the follow-up was skipped.
    reply_text: str
    # The version of the turn the browser last saw.
    base_version: int = Field(ge=1)


class FinishSessionRequest(BaseModel):
    """``answer`` is a last answer that has not been saved yet.

    Unknown fields are refused, because an answer sent in the wrong shape would
    otherwise be dropped while the interview finished.
    """

    model_config = {"extra": "forbid"}

    answer: AnswerSubmission | None = None


class FinishSessionResponse(BaseModel):
    session_id: str
    status: Literal["completed"]
    completed_at: datetime | None


class AbandonSessionRequest(BaseModel):
    model_config = {"extra": "forbid"}

    status: Literal["abandoned"]


class AbandonSessionResponse(BaseModel):
    success: bool


class SessionSummary(BaseModel):
    session_id: str
    session_type: str
    status: str
    created_at: datetime
    completed_at: datetime | None
    question_count: int
    answered_count: int
    average_rating: float | None
    duration_minutes: int | None = None


class SessionListResponse(BaseModel):
    sessions: list[SessionSummary]
    # Send as ``cursor`` to get the next page. None on the last one.
    next_cursor: str | None = None


class UnfinishedSessionResponse(BaseModel):
    session: SessionSummary | None


class DashboardStatsResponse(BaseModel):
    interviews_completed: int
    questions_answered: int
    average_feedback_score: int | None = None
    practice_streak_days: int


class WeeklyProgressItem(BaseModel):
    day: str
    questions: int


class WeeklyProgressResponse(BaseModel):
    items: list[WeeklyProgressItem]


class WeeklyGoalUpdateRequest(BaseModel):
    target_sessions: int = Field(ge=1, le=50)


class WeeklyGoalResponse(BaseModel):
    target_sessions: int
    completed_sessions: int
    percent_complete: int
    week_start: datetime
    week_end: datetime


class FocusAreaResponse(BaseModel):
    focus_area: str | None
    detail: str
    supporting_category: str | None
    average_recent_score: float | None
    report_count: int


class SessionTurnDetail(BaseModel):
    turn_index: int
    question: PlannedQuestion
    answer_text: str
    answer_version: int
    evaluation_status: Literal["not_needed", "pending", "scored", "failed"]
    evaluation: TurnEvaluation | None
    # None when no follow-up was asked.
    follow_up: FollowUp | None = None

    @model_validator(mode="after")
    def drop_unmatched_quotes(self):
        # Answers scored before quotes were checked still hold what the model wrote.
        if self.evaluation is not None:
            reply = (self.follow_up.reply_text or "") if self.follow_up else ""
            self.evaluation = check_evaluation_quotes(self.evaluation, self.answer_text, reply)[0]
        return self


class NextStepResponse(BaseModel):
    turn: SessionTurnDetail


class SessionDetailResponse(BaseModel):
    session_id: str
    session_type: str
    started_at: datetime
    status: str
    created_at: datetime
    completed_at: datetime | None
    session_plan: SessionPlan
    turns: list[SessionTurnDetail]
