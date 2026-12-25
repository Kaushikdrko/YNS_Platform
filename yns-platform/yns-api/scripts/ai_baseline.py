"""Speed, tokens and cost of AI calls, read from the API's log lines.

    python scripts/ai_baseline.py api.log [more.log ...]
    some-command | python scripts/ai_baseline.py

Lines that are not JSON are skipped. Only names, numbers and IDs are read.
"""

import argparse
import json
import math
import sys
from collections import defaultdict
from typing import Iterable

# US dollars per million tokens (input, output with thinking), for the global
# endpoint. Read on PRICES_DATE: check them again before relying on a total.
PRICES_DATE = "2026-12-24"
PRICES = {"gemini-3.5-flash-lite": (0.30, 2.50)}
NON_GLOBAL_SURCHARGE = 0.10


def read_events(lines: Iterable[str]) -> list[dict]:
    events = []
    for line in lines:
        # A log viewer may put a time or a name before the JSON.
        start = line.find("{")
        if start < 0:
            continue
        try:
            entry = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(entry, dict) and "event" in entry:
            events.append(entry)
    return events


def percentile(values: list[float], percent: int) -> float:
    """Nearest rank: always one of the measured values."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(percent / 100 * len(ordered)) - 1)]


def attempt_cost(attempt: dict, location: str) -> float | None:
    """None if the model has no price. An attempt that reported no tokens costs 0."""
    price = PRICES.get(attempt.get("model"))
    if price is None:
        return None
    output = (attempt.get("output_tokens") or 0) + (attempt.get("thought_tokens") or 0)
    dollars = ((attempt.get("input_tokens") or 0) * price[0] + output * price[1]) / 1_000_000
    return dollars if location == "global" else dollars * (1 + NON_GLOBAL_SURCHARGE)


def summarize(events: list[dict], location: str = "us") -> dict:
    attempts = [event for event in events if event["event"] == "ai_attempt"]
    by_task = defaultdict(list)
    for attempt in attempts:
        by_task[attempt["task"]].append(attempt)

    tasks = {}
    for task, rows in sorted(by_task.items()):
        # One line per call is final. Older logs lack the whole call's time.
        times = [
            row.get("elapsed_ms", row["duration_ms"]) for row in rows if not row["will_retry"]
        ]
        costs = [attempt_cost(row, location) for row in rows]
        tasks[task] = {
            "calls": len(times),
            "attempts": len(rows),
            "failed": sum(1 for row in rows if not row["will_retry"] and row["result"] != "ok"),
            "p50_ms": percentile(times, 50) if times else None,
            "p95_ms": percentile(times, 95) if times else None,
            "input_tokens": sum(row.get("input_tokens") or 0 for row in rows),
            "output_tokens": sum(row.get("output_tokens") or 0 for row in rows),
            "thought_tokens": sum(row.get("thought_tokens") or 0 for row in rows),
            "cost": None if None in costs else sum(costs),
        }

    # A request ID leads to the session it was about.
    session_of = {}
    created = set()
    for event in events:
        if event["event"] in ("session_created", "session_request"):
            session_of[event["request_id"]] = event["session_id"]
            if event["event"] == "session_created":
                created.add(event["session_id"])

    session_costs = defaultdict(float)
    finished = set()
    unpriced = set()
    outside_sessions = 0
    for attempt in attempts:
        session_id = session_of.get(attempt.get("request_id"))
        if session_id is None:
            outside_sessions += 1
            continue
        cost = attempt_cost(attempt, location)
        if cost is None:
            unpriced.add(session_id)
        else:
            session_costs[session_id] += cost
        if attempt["task"] == "write_report" and attempt["result"] == "ok":
            finished.add(session_id)

    # Whole interviews only: started within these logs and given a report.
    complete = [session_costs[s] for s in sorted((created & finished) - unpriced)]
    return {
        "tasks": tasks,
        "sessions": {
            "complete": len(complete),
            "mean_cost": sum(complete) / len(complete) if complete else None,
            "p50_cost": percentile(complete, 50) if complete else None,
            "p95_cost": percentile(complete, 95) if complete else None,
        },
        "attempts_outside_sessions": outside_sessions,
        "attempts_without_tokens": sum(1 for a in attempts if a.get("input_tokens") is None),
    }


def _dollars(value: float | None) -> str:
    return "unknown" if value is None else f"${value:.5f}"


def format_summary(summary: dict, location: str) -> str:
    out = [f"Prices read {PRICES_DATE}, location {location}. Times are for a whole call.", ""]
    out.append(
        f"{'task':<20}{'calls':>6}{'tries':>6}{'failed':>7}{'p50 s':>8}{'p95 s':>8}"
        f"{'in':>9}{'out':>8}{'thought':>9}{'cost':>11}"
    )
    for name, task in summary["tasks"].items():
        p50, p95 = (
            "-" if task[key] is None else f"{task[key] / 1000:.1f}" for key in ("p50_ms", "p95_ms")
        )
        out.append(
            f"{name:<20}{task['calls']:>6}{task['attempts']:>6}{task['failed']:>7}{p50:>8}{p95:>8}"
            f"{task['input_tokens']:>9}{task['output_tokens']:>8}{task['thought_tokens']:>9}"
            f"{_dollars(task['cost']):>11}"
        )
    sessions = summary["sessions"]
    out += [
        "",
        f"Cost per session, over {sessions['complete']} started and reported in these logs:",
        f"  mean {_dollars(sessions['mean_cost'])}, p50 {_dollars(sessions['p50_cost'])},"
        f" p95 {_dollars(sessions['p95_cost'])}",
        f"Attempts outside any session: {summary['attempts_outside_sessions']}",
        f"Attempts that reported no tokens: {summary['attempts_without_tokens']}"
        " (they may still be billed, so costs are a lower bound)",
    ]
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("logs", nargs="*", type=argparse.FileType("r", errors="replace"))
    parser.add_argument("--location", default="us", help="GCP_LOCATION the calls used")
    args = parser.parse_args()

    events = [event for log in args.logs or [sys.stdin] for event in read_events(log)]
    if not any(event["event"] == "ai_attempt" for event in events):
        sys.exit("No ai_attempt lines found.")
    print(format_summary(summarize(events, args.location), args.location))


if __name__ == "__main__":
    main()
