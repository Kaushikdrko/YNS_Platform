"""Latency, tokens and dollars from saved runs."""

from statistics import fmean

from evals import eval_settings, metrics
from evals.tables import table

NOT_RECORDED = "not recorded"


def usage_missing(record: dict) -> bool:
    """Do the saved tokens leave out an attempt that may have been billed?"""
    if "usage_missing" in record:
        return record["usage_missing"] > 0
    # Older runs saved a timeout as zero, and a retried call may hide one.
    attempts = record.get("attempts", 0)
    return attempts > 1 or (attempts == 1 and not record.get("input_tokens"))


def summary(records: list[dict], model: str) -> dict:
    """Figures per scoring call. None means the files don't say."""
    found = {
        "calls": len(records),
        "failed": sum("error" in record for record in records),
        "retried": sum(record.get("attempts", 0) > 1 for record in records),
        "p50_ms": None,
        "p95_ms": None,
        "input_tokens": None,
        "output_tokens": None,
        "per_100": None,
        # Above 0, the token and dollar figures are lower bounds.
        "usage_missing": sum(map(usage_missing, records)),
    }
    if all("latency_ms" in record for record in records):
        # Failed calls count: the student waited for them too.
        times = [record["latency_ms"] for record in records]
        found["p50_ms"], found["p95_ms"] = metrics.percentile(times, 50), metrics.percentile(times, 95)
    if all("input_tokens" in record for record in records):
        found["input_tokens"] = fmean(record["input_tokens"] for record in records)
        # Thinking tokens bill as output.
        found["output_tokens"] = fmean(
            record["output_tokens"] + record["thought_tokens"] for record in records
        )
        price = eval_settings.PRICES.get(model)
        if price:
            # Cached input is charged at the full price, so this errs high on input.
            found["per_100"] = 100 * (
                found["input_tokens"] * price[0] + found["output_tokens"] * price[1]
            ) / 1_000_000
    return found


def _show(value: float | None, pattern: str) -> str:
    return NOT_RECORDED if value is None else pattern.format(value)


def section(versions: dict[str, dict]) -> list[str]:
    rows = []
    for name, version in versions.items():
        found = summary(version["records"], version["model"])
        bound = "at least " if found["usage_missing"] else ""
        money = _show(found["per_100"], bound + "${:.4f}")
        if found["per_100"] is None and found["input_tokens"] is not None:
            money = "no price for this model"
        rows.append([
            name, version["model"], found["calls"], found["failed"], found["retried"],
            _show(found["p50_ms"], "{:.0f}"), _show(found["p95_ms"], "{:.0f}"),
            _show(found["input_tokens"], bound + "{:.0f}"), _show(found["output_tokens"], bound + "{:.0f}"), money,
        ])
    head = ["Version", "Model", "Calls", "Failed", "Retried", "p50 ms", "p95 ms",
            "Input tokens per call", "Output and thinking per call", "Dollars per 100 answers"]
    return [
        "## Latency and cost",
        "",
        f"Prices as of {eval_settings.PRICES_DATE}. A timed out attempt reports no tokens but may be billed, so figures with such a call read \"at least\".",
        "",
        *table(head, rows),
    ]
