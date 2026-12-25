from typing import Literal

from pydantic import BaseModel, Field

from app.core.schemas.student import JobPostingFacts

SessionType = Literal["behavioral", "technical", "mixed", "resume", "job_posting"]
QuestionCategory = Literal["behavioral", "technical", "values"]
QuestionDifficulty = Literal["warmup", "core", "stretch"]
# The scoring skills for new plans and evaluations. planner_prompt.py defines them.
Skill = Literal[
    "specificity",
    "self_awareness",
    "technical_depth",
    "ownership",
    "alignment_to_passion",
    "communication_clarity",
    "problem_solving",
]


class PlannedQuestion(BaseModel):
    model_config = {"extra": "forbid"}

    id: str
    category: QuestionCategory
    difficulty: QuestionDifficulty
    text: str
    intent: str
    rubric_focus: list[str] = Field(default_factory=list)


class SessionPlan(BaseModel):
    model_config = {"extra": "forbid"}

    session_type: SessionType
    questions: list[PlannedQuestion]
    target_minutes: int = 20
    job_posting_context: JobPostingFacts | None = None
    use_job_posting: bool = True


class NewPlannedQuestion(PlannedQuestion):
    """What the planner may return. Stored questions may use older skill names."""

    rubric_focus: list[Skill] = Field(min_length=2, max_length=3)


class NewSessionPlan(SessionPlan):
    questions: list[NewPlannedQuestion] = Field(min_length=1)
