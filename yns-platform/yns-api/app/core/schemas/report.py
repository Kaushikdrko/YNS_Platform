from pydantic import BaseModel, Field, field_validator

from app.core.schemas.session import QuestionCategory


class CategoryScore(BaseModel):
    model_config = {"extra": "forbid"}

    category: QuestionCategory
    score: int = Field(ge=1, le=5)
    notes: str


class NewReportPoint(BaseModel):
    """A strength or growth area as the report writer must return it."""

    model_config = {"extra": "forbid"}

    text: str = Field(description="About the answer's content only, never the student's attitude.")
    # Exact words from the answer to question ``question_id``.
    quote: str | None
    # The question's number as the prompt labels it, starting at 1.
    question_id: int


class NewSessionReport(BaseModel):
    model_config = {"extra": "forbid"}

    overall: int = Field(ge=1, le=5)
    category_breakdown: list[CategoryScore]
    # Empty when no answer showed a real strength.
    strengths: list[NewReportPoint] = Field(max_length=3)
    growth_areas: list[NewReportPoint] = Field(min_length=2, max_length=3)
    recommended_next_steps: list[str] = Field(min_length=3, max_length=3)


class ReportPoint(BaseModel):
    text: str
    quote: str | None = None
    question_id: int | None = None


class SessionReport(BaseModel):
    """A saved report. Old ones hold each strength and growth area as plain text."""

    overall: int = Field(ge=1, le=5)
    category_breakdown: list[CategoryScore]
    strengths: list[ReportPoint]
    growth_areas: list[ReportPoint]
    recommended_next_steps: list[str]

    @field_validator("strengths", "growth_areas", mode="before")
    @classmethod
    def read_plain_text(cls, points):
        if not isinstance(points, list):
            return points
        return [{"text": point} if isinstance(point, str) else point for point in points]
