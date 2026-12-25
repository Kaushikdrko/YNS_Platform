from typing import Literal

from pydantic import BaseModel, Field

from app.services.company_research.models import ResearchClaim

ResearchStatus = Literal["disabled", "idle", "pending", "ready", "insufficient_evidence"]


class ResearchAvailability(BaseModel):
    enabled: bool


class PracticeResearch(BaseModel):
    status: ResearchStatus
    claims: list[ResearchClaim] = Field(default_factory=list)
    message: str | None = None
