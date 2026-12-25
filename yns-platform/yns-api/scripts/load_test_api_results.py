"""Turning the load test's samples into numbers and a Markdown table."""

from collections import Counter
from statistics import median
from typing import Any

from scripts.ai_baseline import percentile
from scripts.load_test_api_scenario import LOCAL_FAILURE, Sample

ENDPOINTS = ("save", "history", "finish", "report")
# Only queue mode sends these, while it waits for a report.
WAIT_ENDPOINTS = ("report check", "status", "session", "report read")
# A reply that is not 200 and is still right: the report is not written yet.
EXPECTED = {("report check", 404)}
# Sent at a steady rate, so only those inside the measurement window are counted.
BACKGROUND = ("save", "history")
# Above this, the client itself fell behind and the run says nothing about the server.
# So does any request the client failed to send.
LATE_LIMIT_SECONDS = 0.1
# Answer saving stalls when the median run's p95 is over this. Twice the idle value
# is reported too, but it is not a stall: idle is small enough for noise to double.
STALL_SECONDS = 0.3

NOT_MEASURED = (
    "Real sign-in is replaced. It makes a network call to Firebase that holds a thread.",
    "The client, the API and Postgres share one machine, so they compete for CPU and the "
    "network costs nothing.",
    "Gemini is simulated: its own limits and latency under load are not measured.",
    "One API process with one worker, direct scoring mode.",
)


QUEUE_NOT_MEASURED = (
    NOT_MEASURED[0],
    NOT_MEASURED[1],
    NOT_MEASURED[2],
    "Cloud Tasks is a local stand-in (scripts/load_test_api_tasks.py). Adding a task costs "
    "nothing, so no request waits for Cloud Tasks, and its real delivery is not measured.",
    "One API process and one worker process, each with one uvicorn worker. Cloud Run may run "
    "more of each.",
)


def _ms(seconds: float) -> int:
    return round(seconds * 1000)


def _spread(values: list[float]) -> dict[str, float] | None:
    if not values:
        return None
    return {"median": median(values), "min": min(values), "max": max(values)}


def summarize_run(
    level: int,
    samples: list[Sample],
    finish_to_report: list[float],
    peaks: dict[str, int],
    *,
    warmup: float,
    window: float,
    report_ends: list[float] | None = None,
) -> dict[str, Any]:
    """One run. Latencies are kept in milliseconds so they can be pooled later.

    ``report_ends`` is for queue mode, where no single request ends with the report.
    """
    latencies: dict[str, list[int]] = {name: [] for name in ENDPOINTS}
    errors: dict[str, Counter] = {name: Counter() for name in ENDPOINTS}
    saved_ms: list[int] = []
    for sample in samples:
        if sample.endpoint in BACKGROUND and not warmup <= sample.scheduled < warmup + window:
            continue
        latencies.setdefault(sample.endpoint, []).append(_ms(sample.latency))
        errors.setdefault(sample.endpoint, Counter())
        if sample.status != 200 and (sample.endpoint, sample.status) not in EXPECTED:
            errors[sample.endpoint][str(sample.status or sample.failure or "no reply")] += 1
        elif sample.endpoint == "save":
            saved_ms.append(_ms(sample.latency))
    lateness = [sample.late for sample in samples]
    late_p99 = percentile(lateness, 99) if lateness else 0.0
    completed = len(finish_to_report)
    # From the first finish to the last report outcome. A failed finish is one too,
    # as no report is asked for after it.
    started = [sample.scheduled for sample in samples if sample.endpoint == "finish"]
    ended = [
        sample.scheduled + sample.latency
        for sample in samples
        if (sample.endpoint == "report" and report_ends is None)
        or (sample.endpoint == "finish" and sample.status != 200)
    ] + (report_ends or [])
    seconds = max(ended) - min(started) if started and ended else 0.0
    local = sum(sample.failure == LOCAL_FAILURE for sample in samples)
    reasons = []
    if late_p99 > LATE_LIMIT_SECONDS:
        reasons.append(f"the client sent late (p99 {_ms(late_p99)} ms)")
    if local:
        reasons.append(f"{local} requests failed on the client's side")
    return {
        "level": level,
        "latencies_ms": latencies,
        "saved_ms": saved_ms,
        "errors": {name: dict(counts) for name, counts in errors.items()},
        "completed_reports": completed,
        "failed_reports": level - completed,
        "reports_per_second": round(completed / seconds, 2) if completed and seconds > 0 else 0.0,
        "finish_to_report_ms": [_ms(value) for value in finish_to_report],
        "peaks": peaks,
        "late_p99_ms": _ms(late_p99),
        "late_max_ms": _ms(max(lateness, default=0.0)),
        # The longest of each part of being late, over all requests.
        "late_parts_ms": {
            "waking": _ms(max((s.woke for s in samples), default=0.0)),
            "connecting": _ms(max((s.connected - s.woke for s in samples), default=0.0)),
            "writing": _ms(max((s.late - s.connected for s in samples if s.connected), default=0.0)),
        },
        "local_failures": local,
        "valid": not reasons,
        "invalid_reason": "; ".join(reasons),
    }


def summarize_level(level: int, runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Every valid run at one level, pooled, with how much the runs differ."""
    valid = [run for run in runs if run["valid"]]
    endpoints = {}
    for name in (*ENDPOINTS, *WAIT_ENDPOINTS):
        pooled = [value for run in valid for value in run["latencies_ms"].get(name, [])]
        if not pooled:
            continue
        errors: Counter = Counter()
        for run in valid:
            errors.update(run["errors"].get(name, {}))
        endpoints[name] = {
            "samples": len(pooled),
            "p50_ms": percentile(pooled, 50),
            "p95_ms": percentile(pooled, 95),
            "p99_ms": percentile(pooled, 99),
            "run_p95_ms": _spread([
                percentile(run["latencies_ms"][name], 95)
                for run in valid if run["latencies_ms"].get(name)
            ]),
            "errors": dict(errors),
        }
    if "save" in endpoints:
        # What the stall is judged by: a save that failed fast is not a fast save.
        endpoints["save"]["ok_run_p95_ms"] = _spread(
            [percentile(run["saved_ms"], 95) for run in valid if run["saved_ms"]]
        )
    waits = [value for run in valid for value in run["finish_to_report_ms"]]
    return {
        "level": level,
        "runs": len(runs),
        "valid_runs": len(valid),
        "endpoints": endpoints,
        "completed_reports": sum(run["completed_reports"] for run in valid),
        "failed_reports": sum(run["failed_reports"] for run in valid),
        "reports_per_second": _spread([run["reports_per_second"] for run in valid]),
        "finish_to_report_ms": {
            "samples": len(waits),
            "p50": percentile(waits, 50),
            "p95": percentile(waits, 95),
            "max": max(waits),
        } if waits else None,
        "peaks": {
            name: max(run["peaks"][name] for run in valid) for name in valid[0]["peaks"]
        } if valid else {},
    }


def find_stall(levels: list[dict[str, Any]]) -> dict[str, Any]:
    """The lowest level where answer saving stalls, and the first over twice idle.

    Only successful saves are timed. A level where a save failed, or with no valid
    run, is inconclusive and takes no part in either.
    """
    spreads: dict[int, dict[str, float]] = {}
    inconclusive: list[int] = []
    failed_saves: dict[int, dict[str, int]] = {}
    for item in levels:
        level, save = item["level"], item["endpoints"].get("save")
        if save and save["errors"]:
            failed_saves[level] = save["errors"]
        if save and not save["errors"] and save["ok_run_p95_ms"]:
            spreads[level] = save["ok_run_p95_ms"]
        else:
            inconclusive.append(level)
    idle = spreads.get(0)

    def first_over(limit: float) -> int | None:
        return next(
            (level for level, spread in sorted(spreads.items())
             if level > 0 and spread["median"] > limit),
            None,
        )

    return {
        "limit_ms": _ms(STALL_SECONDS),
        "level": first_over(_ms(STALL_SECONDS)),
        "idle_run_p95_ms": idle,
        "over_twice_idle_level": None if idle is None else first_over(2 * idle["median"]),
        "judged": sorted(level for level in spreads if level > 0),
        "inconclusive": sorted(inconclusive),
        "failed_saves": failed_saves,
    }


def _headlines(stall: dict[str, Any]) -> list[str]:
    level, unknown = stall["level"], stall["inconclusive"]
    if level is not None:
        found = f"Answer saving first stalls at **{level} students finishing together**"
        if below := [other for other in unknown if other < level]:
            found += f", but levels {below} below it are inconclusive, so it may stall sooner"
    elif unknown or not stall["judged"]:
        found = (
            f"**Inconclusive: whether answer saving stalls is not known.** No stall at levels "
            f"{stall['judged']}; levels {unknown} could not be judged"
        )
    else:
        found = "Answer saving did not stall at any level tried"
    idle = stall["idle_run_p95_ms"]
    if idle is None:
        twice = "Twice idle: idle was not measured."
    else:
        over = stall["over_twice_idle_level"]
        where = "no level judged" if over is None else f"level {over} first"
        twice = (
            f"Over twice idle (not a stall by itself): {where}. Idle save p95, median of runs "
            f"(min-max): {_range(idle)} ms."
        )
    lines = [f"{found} (a stall is a median run p95 of successful saves over {stall['limit_ms']} ms)."]
    if unknown:
        lines += ["", f"Inconclusive levels, with a failed save or no valid run: {unknown}."]
    if stall["failed_saves"]:
        listed = "; ".join(
            f"level {level}: {_errors(errors)}" for level, errors in stall["failed_saves"].items()
        )
        lines += ["", f"**Saves failed in valid runs** ({listed})."]
    lines += [
        "",
        twice,
        "",
        "Only the levels tested were measured, so the real threshold could lie between two of them.",
    ]
    return lines


def _range(spread: dict[str, float] | None) -> str:
    if spread is None:
        return "-"
    return f"{spread['median']:g} ({spread['min']:g}-{spread['max']:g})"


def _errors(errors: dict[str, int]) -> str:
    return ", ".join(f"{count} x {status}" for status, count in sorted(errors.items())) or "none"


def _table(header: list[str], rows: list[list[Any]]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(str(cell) for cell in line) + " |" for line in lines]


def count_provider_calls(subjects: list[str]) -> dict[str, int]:
    """Calls for answers and reports, and how many went beyond the first for each."""
    counts = Counter(subjects)
    found = {}
    for kind, name in (("score", "answer"), ("report", "report")):
        calls = [count for subject, count in counts.items() if subject.startswith(f"{kind}:")]
        found[f"{name}_calls"] = sum(calls)
        found[f"{name}s_called"] = len(calls)
        found[f"{name}_repeats"] = sum(calls) - len(calls)
    found["other_calls"] = len(subjects) - found["answer_calls"] - found["report_calls"]
    return found


def _queue_section(queue: dict[str, Any], runs: list[dict[str, Any]]) -> list[str]:
    """Every run, the invalid ones too: these are counts, not timings."""
    lines = [
        "", "## Queue mode", "",
        f"Cloud Tasks and Gemini were stand-ins. Queue settings from {queue['source']}. "
        "A repeat is a provider call after the first for one answer or one report.",
        "",
    ]
    rows = []
    for run in runs:
        calls, tasks = run["calls"], run["tasks"]
        rows.append([
            run["level"], run["run"],
            f"{calls['answer_calls']} / {calls['answers_called']} / {calls['answer_repeats']}",
            f"{calls['report_calls']} / {calls['reports_called']} / {calls['report_repeats']}",
            f"{run['peaks']['provider_calls']} of {queue['api_cap']}",
            f"{run['worker_peaks']['provider_calls']} of {queue['worker_cap']}",
            f"{run['worker_peaks']['threads_in_use']} / {run['worker_peaks']['db_connections']}",
            f"{tasks['sent']} / {tasks['retried']} / {tasks['dropped']} / "
            f"{tasks['delivered_twice']} / {tasks['abandoned']}",
            tasks["swept"],
            "yes" if run["drained"] else "NO",
        ])
    return lines + _table(
        ["level", "run", "answer calls / answers / repeats", "report calls / reports / repeats",
         "API calls at once", "worker calls at once", "worker threads / DB connections",
         "tasks sent / retried / dropped / twice / abandoned", "requeued by sweep", "queue emptied"],
        rows,
    )


def to_markdown(report: dict[str, Any]) -> str:
    levels = report["levels"]
    lines = [f"# API load test: {report['label']}", ""]
    lines += [f"- {name}: {value}" for name, value in report["environment"].items()]
    lines += [f"- {name}: {value}" for name, value in report["settings"].items()]
    lines += [
        "",
        *_headlines(report["stall"]),
        "",
        "## Latency",
        "",
        "Milliseconds from the scheduled send time, pooled over valid runs, failed requests "
        "included. With few samples p99 is close to the maximum.",
        "",
    ]
    lines += _table(
        ["level", "endpoint", "samples", "p50", "p95", "p99", "run p95 median (min-max)", "errors"],
        [
            [item["level"], name, stats["samples"], stats["p50_ms"], stats["p95_ms"],
             stats["p99_ms"], _range(stats["run_p95_ms"]), _errors(stats["errors"])]
            for item in levels for name, stats in item["endpoints"].items()
        ],
    )
    lines += [
        "", "## Reports and peaks", "",
        "Peaks are the highest of any valid run. Reports per second counts completed reports "
        "over the time from the first finish to the last report outcome, failures included.",
        "",
    ]
    rows = []
    for item in levels:
        waits, peaks = item["finish_to_report_ms"], item["peaks"]
        rows.append([
            item["level"],
            f"{item['valid_runs']}/{item['runs']}",
            item["completed_reports"],
            item["failed_reports"],
            _range(item["reports_per_second"]),
            f"{waits['p50']} / {waits['p95']} / {waits['max']}" if waits else "-",
            *(peaks.get(name, "-") for name in
              ("threads_in_use", "threads_waiting", "db_connections", "provider_calls")),
        ])
    lines += _table(
        ["level", "valid runs", "reports", "failed reports", "reports/s median (min-max)",
         "finish to report p50 / p95 / max ms", "threads in use", "threads waiting",
         "DB connections", "provider calls"],
        rows,
    )
    if "queue" in report:
        lines += _queue_section(report["queue"], report["runs"])
    invalid = [run for run in report["runs"] if not run["valid"]]
    if invalid:
        listed = ", ".join(f"level {run['level']} ({run['invalid_reason']})" for run in invalid)
        lines += ["", f"**Invalid runs, left out:** {listed}."]
    latest = max((run["late_max_ms"] for run in report["runs"]), default=0)
    lines += ["", f"The latest any request had been sent: {latest} ms after its scheduled time.",
              "", "## Not measured", ""]
    lines += [f"- {note}" for note in (QUEUE_NOT_MEASURED if "queue" in report else NOT_MEASURED)]
    return "\n".join(lines) + "\n"
