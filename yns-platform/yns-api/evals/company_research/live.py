"""Plan and record an operator-approved live evaluation."""

import math
import time
from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from statistics import median

from evals.company_research.checks import check_result


@dataclass(frozen=True)
class Employer:
    name: str
    job_title: str
    note: str = ""


# Public research targets. The titles are prompts, not claims of open jobs.
EMPLOYERS = (
    Employer("826 Valencia", "Youth programs assistant", "Community organization"),
    Employer("CodeAI", "Education programs intern"),
    Employer("Wikimedia Foundation", "Education programs intern"),
    Employer("Square", "Customer support specialist", "Ambiguous employer name"),
    Employer("Mercury", "Banking customer support associate", "Ambiguous name with a role clue"),
)

DEFAULT_LIVE_LIMITS = {
    "max_searches": 1,
    "max_page_reads": 4,
    "max_model_calls": 7,
    "max_graph_steps": 12,
    "timeout_seconds": 32.0,
    "max_cost_usd": 0.08,
}
SUPPORT_RATINGS = ("supported", "unsupported", "source_unavailable")
USEFULNESS_RATINGS = ("useful", "needs_work", "not_useful")


def live_limits(total: Decimal, roster: tuple[Employer, ...] = EMPLOYERS) -> dict:
    if not total.is_finite() or total <= 0:
        raise ValueError("The total estimated budget must be finite and positive.")
    default_per_case = Decimal(str(DEFAULT_LIVE_LIMITS["max_cost_usd"]))
    per_case = min(total / len(roster), default_per_case).quantize(
        Decimal("0.000000001"), rounding=ROUND_DOWN,
    )
    if per_case <= 0:
        raise ValueError("The total estimated budget is too small for this roster.")
    return DEFAULT_LIVE_LIMITS | {"max_cost_usd": float(per_case)}


def collect_live(research_company, make_limits, total: Decimal, roster: tuple[Employer, ...] = EMPLOYERS) -> dict:
    limits = live_limits(total, roster)
    runs = []
    for employer in roster:
        start = time.perf_counter()
        try:
            result = research_company(employer.name, employer.job_title, limits=make_limits(**limits))
            run = check_result(result, limits, (time.perf_counter() - start) * 1000)
        except Exception as error:
            # Record the type only. Provider exceptions may contain account details.
            run = {
                "status": "error", "claims": [], "metrics": {},
                "wall_ms": round((time.perf_counter() - start) * 1000, 1),
                "problems": [f"The workflow raised {type(error).__name__}."],
            }

        run.update({
            "company": employer.name,
            "job_title": employer.job_title,
            "note": employer.note,
            "review": {"usefulness": None, "notes": ""},
        })
        for claim in run["claims"]:
            claim["review"] = {"support": None, "notes": ""}
        runs.append(run)

        # Halt before the next employer if the workflow did not demonstrate
        # that it kept the budget and deadline for this run.
        if run["problems"]:
            break

    return {
        "requested_total_budget_usd": str(total),
        "planned_employers": len(roster),
        "limits_per_employer": limits,
        "runs": runs,
    }


def _counts(values, allowed):
    result = Counter(values)
    if set(result) - {None, *allowed}:
        raise ValueError("A human review rating has an unknown value.")
    return {"unreviewed": result[None], **{rating: result[rating] for rating in allowed}}


def summarize(report):
    runs = report["runs"]
    latencies = sorted(item["wall_ms"] for item in runs)
    reservations = [
        Decimal(str(item["metrics"]["estimated_max_cost_usd"]))
        for item in runs if item["metrics"].get("estimated_max_cost_usd") is not None
    ]
    model_costs = [
        Decimal(str(item["metrics"]["metered_model_cost_usd"]))
        for item in runs if item["metrics"].get("metered_model_cost_usd") is not None
    ]
    model_calls = sum(item["metrics"].get("model_calls") or 0 for item in runs)
    metered_responses = sum(item["metrics"].get("model_responses_metered") or 0 for item in runs)
    return {
        "completed": len(runs),
        "planned": report["planned_employers"],
        "statuses": dict(Counter(item["status"] for item in runs)),
        "contract_failures": sum(bool(item["problems"]) for item in runs),
        "source_support": _counts(
            (claim["review"]["support"] for item in runs for claim in item["claims"]), SUPPORT_RATINGS,
        ),
        "usefulness": _counts((item["review"]["usefulness"] for item in runs), USEFULNESS_RATINGS),
        "wall_latency_ms": {
            "median": median(latencies) if latencies else None,
            "p95": latencies[math.ceil(0.95 * len(latencies)) - 1] if latencies else None,
            "max": latencies[-1] if latencies else None,
        },
        "estimated_max_cost_usd": str(sum(reservations, Decimal(0))),
        "runs_with_cost_metrics": len(reservations),
        "metered_model_cost_usd": str(sum(model_costs, Decimal(0))) if model_costs else None,
        "model_responses_metered": metered_responses,
        "model_calls_without_confirmed_usage": model_calls - metered_responses,
        "tavily_basic_credits_at_most": sum(item["metrics"].get("searches") or 0 for item in runs),
    }
