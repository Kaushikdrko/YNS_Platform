"""A bounded LangGraph with two public web tools and extractive evidence."""

import json
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol, TypeVar, TypedDict, cast
from urllib.parse import urlsplit

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context
from pydantic import ValidationError

from app.config import settings
from app.services.ai_errors import AITimeoutError
from app.services.gemini_client import wait_for_provider_call

from .models import (
    MAX_INPUT_CHARS,
    MAX_MODEL_OUTPUT_CHARS,
    MAX_MODEL_OUTPUT_TOKENS,
    MAX_PAGE_CHARS,
    MAX_URLS,
    MAX_VERIFIER_OUTPUT_TOKENS,
    NOT_ENOUGH_INFORMATION,
    Action,
    Finish,
    InsufficientEvidence,
    Read,
    ResearchClaim,
    ResearchLimits,
    ResearchMetrics,
    ResearchResult,
    Verdict,
    parse_decision,
)
from .providers import (
    SELECTOR_SYSTEM,
    SYSTEM,
    VERIFIER_SYSTEM,
    GeminiDecision,
    SearchHit,
    gemini_decision,
    gemini_select,
    gemini_verify,
    public_page,
    tavily_api_key,
    tavily_search,
    web_url,
)

# Reserve Basic Search at pay-as-you-go rates and the fixed Gemini model at
# non-global rates. The model allowance uses UTF-8 bytes as a conservative
# estimate of input tokens, plus framing overhead and the full output cap.
NANODOLLARS_PER_DOLLAR = 1_000_000_000
SEARCH_NANODOLLARS = 8_000_000
MODEL_INPUT_NANODOLLARS = 330
MODEL_OUTPUT_NANODOLLARS = 2_750
MODEL_FRAMING_TOKENS = 512
MAX_TOOL_SECONDS = 8
MAX_PAGE_SECONDS = 5
MIN_READ_ATTEMPTS_BEFORE_ABSTAINING = 2

T = TypeVar("T", covariant=True)


class Provider(Protocol[T]):
    def __call__(self, *args: str, timeout_seconds: float) -> T: ...


class StopResearch(Exception):
    pass


@dataclass
class Run:
    limits: ResearchLimits
    search: Provider[Sequence[SearchHit | str]]
    read_page: Provider[tuple[str, str]]
    model: Provider[str | GeminiDecision]
    selector: Provider[str | GeminiDecision]
    verifier: Provider[str | GeminiDecision]
    started: float = field(default_factory=time.monotonic)
    metrics: ResearchMetrics = field(default_factory=ResearchMetrics)
    reserved: int = 0

    def remaining(self) -> float:
        remaining = self.limits.timeout_seconds - (time.monotonic() - self.started)
        if remaining <= 0:
            raise StopResearch("deadline")
        return remaining

    def step(self) -> None:
        self.remaining()
        if self.metrics.graph_steps >= self.limits.max_graph_steps:
            raise StopResearch("graph_limit")
        self.metrics.graph_steps += 1

    def reserve(self, cost: int) -> None:
        budget = int(Decimal(str(self.limits.max_cost_usd)) * NANODOLLARS_PER_DOLLAR)
        if self.reserved + cost > budget:
            raise StopResearch("cost_limit")
        self.reserved += cost

    def call(self, provider: Provider[T], *args: str, max_seconds: float = MAX_TOOL_SECONDS) -> T:
        seconds = min(max_seconds, self.remaining())
        try:
            value = wait_for_provider_call(lambda: provider(*args, timeout_seconds=seconds), seconds)
        except AITimeoutError:
            self.remaining()
            raise TimeoutError("Provider timed out") from None
        self.remaining()
        return value

    def result(self, claims: list[ResearchClaim], reason: str | None = None) -> ResearchResult:
        self.metrics.elapsed_ms = int((time.monotonic() - self.started) * 1_000)
        self.metrics.estimated_max_cost_usd = self.reserved / NANODOLLARS_PER_DOLLAR
        return ResearchResult(
            status="ready" if claims else "insufficient_evidence",
            claims=claims,
            message=None if claims else NOT_ENOUGH_INFORMATION,
            reason=reason,
            metrics=self.metrics,
        )

    def record_model_usage(self, decision: GeminiDecision) -> None:
        if decision.input_tokens is None:
            return
        input_rate, output_rate = (300, 2_500) if settings.gcp_location == "global" else (
            MODEL_INPUT_NANODOLLARS, MODEL_OUTPUT_NANODOLLARS,
        )
        cost = decision.input_tokens * input_rate + decision.output_tokens * output_rate
        self.metrics.metered_model_cost_usd = round(
            (self.metrics.metered_model_cost_usd or 0) + cost / NANODOLLARS_PER_DOLLAR, 9
        )
        self.metrics.model_responses_metered += 1

    def ask(
        self, provider: Provider[str | GeminiDecision], prompt: str, system: str, max_output_tokens: int
    ) -> str:
        if self.metrics.model_calls >= self.limits.max_model_calls:
            raise StopResearch("model_limit")
        input_allowance = len(system.encode()) + len(prompt.encode()) + MODEL_FRAMING_TOKENS
        self.reserve(
            input_allowance * MODEL_INPUT_NANODOLLARS
            + max_output_tokens * MODEL_OUTPUT_NANODOLLARS
        )
        self.metrics.model_calls += 1
        try:
            raw = self.call(provider, prompt)
        except StopResearch:
            raise
        except Exception:
            raise StopResearch("model_unavailable") from None
        if isinstance(raw, GeminiDecision):
            self.record_model_usage(raw)
            raw = raw.text
        if not isinstance(raw, str) or len(raw) > MAX_MODEL_OUTPUT_CHARS:
            raise StopResearch("invalid_decision")
        return raw


class ResearchState(TypedDict, total=False):
    company: str
    job_title: str
    hits: dict[str, str]
    tried: list[str]
    pages: dict[str, str]
    decision: Action
    claims: list[ResearchClaim]


def decide(state: ResearchState, runtime: Runtime[Run]) -> dict[str, Action]:
    run = runtime.context
    run.step()
    available = {url: title for url, title in state["hits"].items() if url not in state["tried"]}
    remaining_reads = run.limits.max_page_reads - run.metrics.page_reads
    prompt = json.dumps(
        {
            "company": state["company"],
            "job_title": state["job_title"],
            "search_available": run.metrics.searches < run.limits.max_searches,
            "available_urls": list(available),
            "search_result_titles": {url: title for url, title in available.items() if title},
            "remaining_reads": remaining_reads,
            "pages_read": state["pages"],
        },
        ensure_ascii=False,
    )
    raw = run.ask(run.model, prompt, SYSTEM, MAX_MODEL_OUTPUT_TOKENS)
    try:
        decision = parse_decision.validate_json(raw)
    except ValidationError:
        raise StopResearch("invalid_decision") from None
    if (
        isinstance(decision, InsufficientEvidence)
        and available
        and remaining_reads
        and run.metrics.page_reads < MIN_READ_ATTEMPTS_BEFORE_ABSTAINING
    ):
        # One weak search hit is common. Try the next ranked page before stopping.
        decision = Read(action="read", url=next(iter(available)))
    return {"decision": decision}


def search_web(state: ResearchState, runtime: Runtime[Run]) -> dict[str, dict[str, str]]:
    run = runtime.context
    run.step()
    if run.metrics.searches >= run.limits.max_searches:
        raise StopResearch("search_limit")
    run.reserve(SEARCH_NANODOLLARS)
    run.metrics.searches += 1
    try:
        candidates = run.call(run.search, state["company"], state["job_title"])
    except StopResearch:
        raise
    except Exception:
        raise StopResearch("search_unavailable") from None
    hits = {}
    for candidate in candidates[:MAX_URLS]:
        hit = candidate if isinstance(candidate, SearchHit) else SearchHit(candidate)
        if web_url(hit.url):
            hits.setdefault(hit.url, hit.title[:120])
    if not hits:
        raise StopResearch("no_search_results")
    run.metrics.candidate_hosts = [urlsplit(url).hostname for url in hits]
    return {"hits": hits}


def read_page(state: ResearchState, runtime: Runtime[Run]) -> dict[str, Any]:
    run = runtime.context
    run.step()
    url = cast(Read, state["decision"]).url
    if url not in state["hits"] or url in state["tried"]:
        raise StopResearch("unavailable_url")
    if run.metrics.page_reads >= run.limits.max_page_reads:
        raise StopResearch("read_limit")
    run.metrics.page_reads += 1
    run.metrics.attempted_page_hosts.append(urlsplit(url).hostname)
    tried = [*state["tried"], url]
    try:
        final_url, text = run.call(run.read_page, url, max_seconds=MAX_PAGE_SECONDS)
    except StopResearch:
        raise
    except Exception:
        return {"tried": tried}

    text = " ".join(text[:MAX_PAGE_CHARS].split())
    if not text or not web_url(final_url) or final_url in state["pages"]:
        return {"tried": tried}
    run.metrics.pages_with_text += 1
    host = urlsplit(final_url).hostname
    if host is not None:
        run.metrics.readable_page_hosts.append(host)
    if final_url != url and final_url not in tried:
        tried.append(final_url)
    return {"tried": tried, "pages": {**state["pages"], final_url: text}}


def select_excerpt(state: ResearchState, run: Run) -> Finish:
    # Never spend the last model call on a proposal we cannot verify.
    if not state["pages"] and run.metrics.page_reads:
        raise StopResearch("no_readable_pages")
    if not state["pages"] or run.metrics.model_calls + 2 > run.limits.max_model_calls:
        raise StopResearch("weak_or_ambiguous_evidence")
    prompt = json.dumps(
        {
            "phase": "select_excerpt",
            "company": state["company"],
            "job_title": state["job_title"],
            "pages_read": state["pages"],
        },
        ensure_ascii=False,
    )
    raw = run.ask(run.selector, prompt, SELECTOR_SYSTEM, MAX_MODEL_OUTPUT_TOKENS)
    try:
        proposal = parse_decision.validate_json(raw)
    except ValidationError:
        raise StopResearch("invalid_decision") from None
    if isinstance(proposal, InsufficientEvidence):
        raise StopResearch("weak_or_ambiguous_evidence")
    if not isinstance(proposal, Finish) or len(proposal.claims) != 1:
        raise StopResearch("invalid_decision")
    return proposal


def validate_evidence(state: ResearchState, runtime: Runtime[Run]) -> dict[str, list[ResearchClaim]]:
    run = runtime.context
    run.step()
    decision = state["decision"]
    if isinstance(decision, InsufficientEvidence):
        decision = select_excerpt(state, run)
    if not isinstance(decision, Finish):
        raise StopResearch("weak_or_ambiguous_evidence")

    claims = []
    seen = set()
    for item in decision.claims:
        excerpt = item.excerpt.strip()
        page = state["pages"].get(item.source_url, "")
        if len(excerpt) < 25 or excerpt not in page:
            raise StopResearch("unsupported_evidence")
        if excerpt not in seen:
            claims.append(ResearchClaim(text=excerpt, source_url=item.source_url, excerpt=excerpt))
            seen.add(excerpt)
    prompt = json.dumps(
        {
            "phase": "verify_evidence",
            "company": state["company"],
            "job_title": state["job_title"],
            "pages_read": state["pages"],
            "proposed_claims": [claim.model_dump() for claim in claims],
        },
        ensure_ascii=False,
    )
    raw = run.ask(run.verifier, prompt, VERIFIER_SYSTEM, MAX_VERIFIER_OUTPUT_TOKENS)
    try:
        supported = Verdict.model_validate_json(raw).supported
    except ValidationError:
        supported = False
    if not supported:
        raise StopResearch("unverified_evidence")
    return {"claims": claims}


def next_node(state: ResearchState) -> Literal["search_web", "read_page", "validate_evidence"]:
    action = state["decision"].action
    if action == "search":
        return "search_web"
    if action == "read":
        return "read_page"
    return "validate_evidence"


workflow = StateGraph(ResearchState, context_schema=Run)
workflow.add_node(decide)
workflow.add_node(search_web)
workflow.add_node(read_page)
workflow.add_node(validate_evidence)
workflow.add_edge(START, "decide")
workflow.add_conditional_edges("decide", next_node)
workflow.add_edge("search_web", "decide")
workflow.add_edge("read_page", "decide")
workflow.add_edge("validate_evidence", END)
graph = workflow.compile()


def research_company(
    company: str,
    job_title: str,
    *,
    search: Provider[Sequence[SearchHit | str]] | None = None,
    read_page: Provider[tuple[str, str]] | None = None,
    model: Provider[str | GeminiDecision] | None = None,
    limits: ResearchLimits | None = None,
) -> ResearchResult:
    """Research one employer and role. The caller supplies only these two fields."""
    run = Run(
        limits=limits if limits is not None else ResearchLimits(),
        search=search if search is not None else tavily_search,
        read_page=read_page if read_page is not None else public_page,
        model=model if model is not None else gemini_decision,
        selector=model if model is not None else gemini_select,
        verifier=model if model is not None else gemini_verify,
    )
    company, job_title = company.strip(), job_title.strip()
    if not (0 < len(company) <= MAX_INPUT_CHARS and 0 < len(job_title) <= MAX_INPUT_CHARS):
        return run.result([], "missing_or_invalid_target")
    if search is None and not tavily_api_key():
        return run.result([], "search_unavailable")

    state = ResearchState(company=company, job_title=job_title, hits={}, tried=[], pages={})
    try:
        with tracing_context(enabled=False):
            output = graph.invoke(
                state,
                context=run,
                config={"recursion_limit": run.limits.max_graph_steps + 2},
            )
        run.remaining()
    except StopResearch as error:
        return run.result([], str(error))
    except GraphRecursionError:
        return run.result([], "graph_limit")
    return run.result(output["claims"])
