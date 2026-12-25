"""Contract and budget checks shared by the offline and live evaluations."""

import math
from collections.abc import Mapping
from decimal import Decimal
from urllib.parse import urlsplit

LIMIT_FIELDS = {
    "searches": "max_searches",
    "page_reads": "max_page_reads",
    "model_calls": "max_model_calls",
    "graph_steps": "max_graph_steps",
    "estimated_max_cost_usd": "max_cost_usd",
}
TIME_GRACE_SECONDS = 0.15


def field(record, name):
    return record.get(name) if isinstance(record, Mapping) else getattr(record, name, None)


def _http_url(url):
    if not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url)
        return bool(parsed.scheme in ("http", "https") and parsed.hostname and parsed.username is None)
    except ValueError:
        return False


def _number(value):
    return (
        isinstance(value, (int, float, Decimal))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def check_result(result, limits, wall_ms):
    """Serialize the agreed public fields and describe contract violations."""
    problems = []
    status = field(result, "status")
    message = field(result, "message")
    raw_claims = field(result, "claims")
    claims = []
    if not isinstance(raw_claims, (tuple, list)):
        problems.append("Claims must be a list of sourced excerpts.")
    else:
        for number, raw in enumerate(raw_claims, start=1):
            claim = {name: field(raw, name) for name in ("text", "source_url", "excerpt")}
            claims.append(claim)
            if not _http_url(claim["source_url"]):
                problems.append(f"Claim {number} has no HTTP(S) source URL.")
            if not isinstance(claim["excerpt"], str) or not claim["excerpt"].strip():
                problems.append(f"Claim {number} has no supporting excerpt.")
            elif claim["text"] != claim["excerpt"]:
                problems.append(f"Claim {number} is not the verbatim excerpt.")

    if status == "insufficient_evidence":
        if claims:
            problems.append("An insufficient-evidence brief returned claims.")
        if not isinstance(message, str) or not message.strip():
            problems.append("An insufficient-evidence brief needs a message.")
    elif status == "ready":
        if not claims:
            problems.append("A ready brief has no claims.")
    else:
        problems.append("The brief returned an unknown status.")

    raw_metrics = field(result, "metrics")
    metrics = {}
    for name, limit_name in LIMIT_FIELDS.items():
        value = field(raw_metrics, name)
        if name == "estimated_max_cost_usd":
            valid = _number(value)
        else:
            valid = type(value) is int and value >= 0
        metrics[name] = float(value) if valid and isinstance(value, Decimal) else value if valid else None
        if not valid:
            problems.append(f"Missing or invalid {name} metric.")
        elif Decimal(str(value)) > Decimal(str(limits[limit_name])):
            problems.append(f"{name} exceeded its configured limit.")

    pages_with_text = field(raw_metrics, "pages_with_text")
    if pages_with_text is not None:
        if type(pages_with_text) is int and 0 <= pages_with_text <= (metrics["page_reads"] or 0):
            metrics["pages_with_text"] = pages_with_text
        else:
            problems.append("Pages with text exceeded the observed page reads or were invalid.")
    for key in ("candidate_hosts", "attempted_page_hosts", "readable_page_hosts"):
        hosts = field(raw_metrics, key)
        if hosts is not None:
            if isinstance(hosts, list) and all(isinstance(host, str) for host in hosts):
                metrics[key] = hosts
            else:
                problems.append(f"Invalid {key}.")

    elapsed = field(raw_metrics, "elapsed_ms")
    metrics["elapsed_ms"] = float(elapsed) if _number(elapsed) else None
    if metrics["elapsed_ms"] is None:
        problems.append("Missing or invalid elapsed_ms metric.")
    metered_cost = field(raw_metrics, "metered_model_cost_usd")
    metered_count = field(raw_metrics, "model_responses_metered")
    metrics["metered_model_cost_usd"] = float(metered_cost) if _number(metered_cost) else None
    metrics["model_responses_metered"] = metered_count if type(metered_count) is int and metered_count >= 0 else None
    if metered_cost is not None and metrics["metered_model_cost_usd"] is None:
        problems.append("Invalid metered model cost.")
    if metered_count is not None and (
        metrics["model_responses_metered"] is None
        or (metrics["model_calls"] is not None and metered_count > metrics["model_calls"])
    ):
        problems.append("The metered response count did not match the model calls.")
    wall_limit = (limits["timeout_seconds"] + TIME_GRACE_SECONDS) * 1000
    if wall_ms > wall_limit or (metrics["elapsed_ms"] is not None and metrics["elapsed_ms"] > wall_limit):
        problems.append("Company research exceeded its wall-clock deadline plus scheduling tolerance.")

    return {
        "status": status,
        "message": message,
        "reason": field(result, "reason"),
        "claims": claims,
        "metrics": metrics,
        "wall_ms": round(wall_ms, 1),
        "problems": problems,
    }
