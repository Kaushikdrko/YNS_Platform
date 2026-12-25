"""Budgets, tool decisions and results for one employer research run."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

MAX_PAGE_CHARS = 4_000
MAX_URL_CHARS = 1_024
MAX_URLS = 8
MAX_MODEL_OUTPUT_TOKENS = 2_048
MAX_VERIFIER_OUTPUT_TOKENS = 1_024
MAX_MODEL_OUTPUT_CHARS = 12_000
MAX_INPUT_CHARS = 160

NOT_ENOUGH_INFORMATION = "Not enough information found"


class ResearchLimits(BaseModel):
    """Callers may lower the limits for a run."""

    model_config = ConfigDict(frozen=True)

    max_searches: int = Field(default=1, ge=0, le=1)
    max_page_reads: int = Field(default=4, ge=0, le=4)
    max_model_calls: int = Field(default=7, ge=0, le=7)
    max_graph_steps: int = Field(default=12, ge=0, le=12)
    timeout_seconds: float = Field(default=32, gt=0, le=32)
    max_cost_usd: float = Field(default=0.08, ge=0, le=0.08)


class ResearchClaim(BaseModel):
    text: str
    source_url: str
    excerpt: str


class ResearchMetrics(BaseModel):
    searches: int = 0
    page_reads: int = 0
    pages_with_text: int = 0
    candidate_hosts: list[str] = Field(default_factory=list)
    attempted_page_hosts: list[str] = Field(default_factory=list)
    readable_page_hosts: list[str] = Field(default_factory=list)
    model_calls: int = 0
    graph_steps: int = 0
    elapsed_ms: int = 0
    model_responses_metered: int = 0
    metered_model_cost_usd: float | None = None
    estimated_max_cost_usd: float = 0


class ResearchResult(BaseModel):
    status: Literal["ready", "insufficient_evidence"]
    claims: list[ResearchClaim] = Field(default_factory=list)
    message: str | None = None
    reason: str | None = None
    metrics: ResearchMetrics


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Search(Decision):
    action: Literal["search"]


class Read(Decision):
    action: Literal["read"]
    url: str = Field(min_length=1, max_length=MAX_URL_CHARS)


class Excerpt(Decision):
    source_url: str = Field(min_length=1, max_length=MAX_URL_CHARS)
    excerpt: str = Field(min_length=25, max_length=300)


class Finish(Decision):
    action: Literal["finish"]
    claims: list[Excerpt] = Field(min_length=1, max_length=3)


class InsufficientEvidence(Decision):
    action: Literal["insufficient_evidence"]


class Verdict(Decision):
    supported: bool = Field(strict=True)


Action = Search | Read | Finish | InsufficientEvidence
parse_decision = TypeAdapter(Annotated[Action, Field(discriminator="action")])
