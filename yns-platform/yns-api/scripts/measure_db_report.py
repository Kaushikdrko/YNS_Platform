"""Turns the samples from ``measure_db_paths`` into tables and files."""

import json
from pathlib import Path
from statistics import mean, median
from typing import Any

from scripts.ai_baseline import percentile
from scripts.measure_db_probe import Sample

TARGET_P95_MS = 300

CAVEATS = """- Local Postgres in Docker, not Cloud SQL: no network delay, other CPU and memory, other settings.
- The test database is kept in memory (`tmpfs`), so disk reads are unrealistically fast.
- All data is synthetic. The **stress** size is larger than real use is expected to be.
- Freshly loaded, then `VACUUM ANALYZE`: no dead rows or bloat. Caches are warm.
- One Python process calls the service functions directly. No HTTP, sign-in or middleware.
  Response time includes building the response and serializing it to JSON.
- Times at many-at-once are a closed loop: a new request starts when one finishes.
- The requests in flight are threads sharing one Python process, so times at many-at-once
  include waiting for Python's global lock. The one-at-a-time figures show the true cost.
- The pool keeps 5 connections and closes up to 10 overflow ones after use, as the app does.
  Opening them again is a real cost under load, shown in the Connect column."""


def _ms(seconds: float) -> float:
    return round(seconds * 1000, 1)


def summarize(samples: list[Sample]) -> dict[str, Any]:
    """Percentiles of the total time and of each part, in milliseconds."""
    if not samples:
        return {"requests": 0}
    held = [sum(sample.held) for sample in samples]
    result: dict[str, Any] = {"requests": len(samples)}
    for name, values in (
        ("total", [sample.total for sample in samples]),
        ("wait", [sample.wait for sample in samples]),
        ("held", held),
    ):
        result[name] = {f"p{p}": _ms(percentile(values, p)) for p in (50, 95, 99)}
    # A mean, because most requests open no connection and a median would show none.
    result["connect_ms"] = _ms(mean(sample.connect for sample in samples))
    for name in ("ping", "database", "python"):
        result[f"{name}_ms"] = _ms(median(getattr(sample, name) for sample in samples))
    result["queries"] = median(sample.queries for sample in samples)
    result["rows_returned"] = median(sample.rows_returned for sample in samples)
    result["checkouts"] = median(len(sample.held) for sample in samples)
    result["longest_hold_ms"] = _ms(max((max(s.held, default=0) for s in samples), default=0))
    result["connections_during_network_call"] = max(s.open_during_network for s in samples)
    return result


def response_sizes(samples: list[Sample]) -> dict[str, int]:
    sizes = [sample.response_bytes for sample in samples]
    return {"p50": percentile(sizes, 50), "max": max(sizes)}


def _table(header: list[str], rows: list[list[Any]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def size_tables(size: dict[str, Any], at_once: int) -> str:
    counts = ", ".join(f"{count:,} {table}" for table, count in size["rows"].items())
    latency, split, holding = [], [], []
    for path in size["paths"]:
        many, alone, plan = path["many"], path["alone"], path["explain"]
        errors = ", ".join(f"{n} x {name}" for name, n in path["errors"].items()) or "none"
        if many["requests"]:
            total = many["total"]
            met = "yes" if total["p95"] < TARGET_P95_MS and not path["errors"] else "**no**"
            latency.append([path["name"], total["p50"], total["p95"], total["p99"], met, errors])
        else:
            latency.append([path["name"], "–", "–", "–", "**no**", errors])
        split.append([
            path["name"], alone["total"]["p50"], alone["database_ms"], alone["python_ms"],
            round(plan["server_ms"], 1), alone["queries"], f"{alone['rows_returned']:,.0f}",
            f"{plan['rows_read']:,}",
            *(f"{path['response_bytes'][key] / 1024:,.1f}" for key in ("p50", "max")),
        ])
        holding.append([
            path["name"], alone["checkouts"], alone["held"]["p50"],
            *(
                [many["held"]["p95"], many["wait"]["p50"], many["wait"]["p95"], many["connect_ms"]]
                if many["requests"] else ["–"] * 4
            ),
            alone["connections_during_network_call"],
        ])
    indexes = [
        [index["name"], f"{index['bytes'] / 1024 / 1024:,.1f}",
         *(index["scans"].get(path["name"], 0) for path in size["paths"])]
        for index in size["indexes"]
    ]
    return "\n\n".join([
        f"## {size['name']}",
        f"{counts}. Database size {size['database_bytes'] / 1024 / 1024:,.0f} MB. "
        f"The heavy student has {size['heavy_interviews']:,} interviews, "
        f"the others {size['interviews']:,}. "
        f"Typical requests cycle through {size['typical_students']:,} of those others.",
        f"### Response time, {at_once} at once (ms)",
        _table(["Path", "p50", "p95", "p99", f"p95 < {TARGET_P95_MS}", "Errors"], latency),
        "### One request at a time (medians, ms)",
        _table(["Path", "Total", "In database", "In Python", "Server (EXPLAIN)", "Queries",
                "Rows returned", "Rows read",
                "Response KB p50", "Response KB max"], split),
        "### Connections (ms)",
        _table(["Path", "Checkouts", "Held, alone p50", f"Held, {at_once} p95", "Wait p50",
                "Wait p95", "Connect (mean)", "Held during Google call"], holding),
        "### Indexes on interview_turns (scans during each path)",
        _table(["Index", "MB", *(path["name"] for path in size["paths"])], indexes),
    ])


def markdown(results: dict[str, Any]) -> str:
    environment = "\n".join(f"- {name}: {value}" for name, value in results["environment"].items())
    at_once = results["environment"]["requests at once"]
    return "\n\n".join([
        "# 15a: database paths", environment, CAVEATS,
        *(size_tables(size, at_once) for size in results["sizes"]),
    ]) + "\n"


def plans_text(results: dict[str, Any]) -> str:
    return "".join(
        f"{'=' * 80}\n{size['name']}: {path['name']}\n{'=' * 80}\n{path['explain']['plans']}\n\n"
        for size in results["sizes"] for path in size["paths"]
    )


def output_paths(directory: Path, label: str) -> list[Path]:
    return [directory / name for name in (f"{label}.json", f"{label}.md", f"{label}-plans.txt")]


def write(directory: Path, label: str, results: dict[str, Any]) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    paths = output_paths(directory, label)
    without_plans = {**results, "sizes": [
        {**size, "paths": [
            {**path, "explain": {k: v for k, v in path["explain"].items() if k != "plans"}}
            for path in size["paths"]
        ]}
        for size in results["sizes"]
    ]}
    for path, text in zip(paths, (
        json.dumps(without_plans, indent=2) + "\n", markdown(results), plans_text(results)
    )):
        path.write_text(text)
    return paths
