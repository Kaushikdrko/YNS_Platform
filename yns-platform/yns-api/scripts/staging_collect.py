"""What Google saw during the staging load runs (item 13): instances, queue waits, AI time.

Reads the logs and metrics for the times in each run's file, and writes
LABEL.server.json and LABEL.server.md beside it. It only reads, and needs no database, so
run it after everything is turned off (metrics arrive a few minutes late):

    .venv/bin/python -m scripts.staging_collect --project yns-interview-staging

Runs that already have these files are skipped. The services need TRACING=log. The spans
hold no student text (app/tracing.py), so neither do the results.
"""

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from scripts.ai_baseline import percentile
from scripts.staging_seed import API_DIR, PROJECT

RUNS = API_DIR.parent / "docs" / "benchmarks" / "staging"
LOGGING_URL = "https://logging.googleapis.com/v2/entries:list"
MONITORING_URL = f"https://monitoring.googleapis.com/v3/projects/{PROJECT}/timeSeries"
PAGE_SIZE = 1000
# Google allows 60 of these requests a minute.
SECONDS_BETWEEN_PAGES = 1.1
MOST_PAGES = 200
SERVICES = ("yns-api", "yns-worker")
SCORE = "POST /tasks/score"
REPORT = "POST /tasks/write-report"
FINISH = "POST /api/sessions/{session_id}/finish"
# What the app logs when work is interrupted, repeated, lost or given up (the recovery drill).
EVENTS = ("worker_exit_after_claim", "lease_replaced", "scoring_not_queued", "scoring_postponed", "sweep_gave_up")


class CollectError(Exception):
    pass


class Google:
    """The two reads this makes, signed in as the owner. Tests use a stand-in."""

    def __init__(self) -> None:
        import google.auth
        from google.auth.transport.requests import AuthorizedSession

        credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        self._session = AuthorizedSession(credentials)

    def _json(self, method: str, url: str, **options: Any) -> dict[str, Any]:
        for wait in (20, 40, 0):
            response = self._session.request(method, url, timeout=60, **options)
            if response.status_code not in (429, 503) or not wait:
                break
            time.sleep(wait)
        if response.status_code != 200:
            raise CollectError(f"Google answered {response.status_code} to a read from {url.split('/')[2]}.")
        return response.json()

    def entries(self, filter_: str) -> list[dict[str, Any]]:
        body = {
            "resourceNames": [f"projects/{PROJECT}"], "filter": filter_,
            "orderBy": "timestamp asc", "pageSize": PAGE_SIZE,
        }
        found: list[dict[str, Any]] = []
        for _ in range(MOST_PAGES):
            page = self._json("POST", LOGGING_URL, json=body)
            found += page.get("entries", [])
            if not page.get("nextPageToken"):
                return found
            body["pageToken"] = page["nextPageToken"]
            time.sleep(SECONDS_BETWEEN_PAGES)
        raise CollectError("There are more log lines than expected. Nothing was saved for this run.")

    def series(self, metric: str, start: str, end: str) -> list[dict[str, Any]]:
        params = {
            "filter": f'metric.type = "{metric}"', "interval.startTime": start, "interval.endTime": end,
        }
        found: list[dict[str, Any]] = []
        while True:
            page = self._json("GET", MONITORING_URL, params=params)
            found += page.get("timeSeries", [])
            if not page.get("nextPageToken"):
                return found
            params["pageToken"] = page["nextPageToken"]


def read_spans(entries: Iterable[dict[str, Any]], start: datetime) -> list[dict[str, Any]]:
    """Each span with its instance, and its start and end in seconds from ``start``."""
    spans = []
    for entry in entries:
        payload = entry.get("jsonPayload") or {}
        if payload.get("event") != "trace_span":
            continue
        begins = float(payload["start_ns"]) / 1e9 - start.timestamp()
        attributes = payload.get("attributes") or {}
        status = attributes.get("http.status_code") or attributes.get("http.response.status_code")
        spans.append({
            "trace": payload["trace_id"], "id": payload["span_id"], "parent": payload.get("parent_span_id"),
            "service": payload["service"], "name": payload["name"],
            "instance": (entry.get("labels") or {}).get("instanceId", ""),
            "start": begins, "end": begins + float(payload["duration_ms"]) / 1000,
            "status": int(status) if status else 0, "attributes": attributes,
        })
    return sorted(spans, key=lambda span: span["start"])


def _ms(seconds: Iterable[float]) -> dict[str, int] | None:
    values = [round(value * 1000) for value in seconds]
    if not values:
        return None
    return {"p50": percentile(values, 50), "p95": percentile(values, 95), "max": max(values)}


def _most_at_once(spans: Iterable[dict[str, Any]]) -> int:
    # At the same moment, an end counts before a start.
    changes = sorted(change for span in spans for change in ((span["start"], 1), (span["end"], -1)))
    most = now = 0
    for _, change in changes:
        now += change
        most = max(most, now)
    return most


def _service(requests: list[dict[str, Any]], calls: list[dict[str, Any]]) -> dict[str, Any]:
    by_name = defaultdict(list)
    by_instance = defaultdict(list)
    for span in requests:
        by_name[span["name"]].append(span)
        by_instance[span["instance"]].append(span)

    def numbers(name: str) -> list[float]:
        return [float(s["attributes"][name]) for s in requests if s["attributes"].get(name) is not None]

    return {
        "requests": {
            name: {
                "count": len(spans),
                "statuses": dict(sorted(Counter(str(span["status"]) for span in spans).items())),
                "ms": _ms(span["end"] - span["start"] for span in spans),
            }
            for name, spans in sorted(by_name.items())
        },
        "most_at_once": _most_at_once(requests),
        # Only instances that got a request. The idle ones are in the metric.
        "instances": sorted(
            (
                {
                    "first_request_second": round(min(span["start"] for span in spans), 1),
                    "requests": len(spans), "most_at_once": _most_at_once(spans),
                }
                for spans in by_instance.values()
            ),
            key=lambda instance: instance["first_request_second"],
        ),
        "thread_wait_ms": _ms(value / 1000 for value in numbers("yns.thread_wait_ms")),
        "most_threads_in_use": max(numbers("yns.threads_in_use"), default=None),
        "ai_calls": dict(sorted(Counter(
            f"{span['attributes'].get('yns.ai.task')} {span['attributes'].get('yns.ai.result')}" for span in calls
        ).items())),
        "ai_ms": _ms(span["end"] - span["start"] for span in calls),
        "most_ai_calls_at_once": _most_at_once(calls),
    }


def _work(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """The finished interviews, each followed from its finish through the queue.

    A task is queued just before the request that queues it ends, so an answer's wait counts
    from the start of the finish, and a report's from the end of the last score's AI call.
    That adds some tenths of a second. A wait includes any earlier attempt that failed.
    """
    # Only a task that made its AI call did the work. The others found it done or taken.
    called = {
        span["parent"]: span["end"] for span in spans
        if span["name"] == "gemini.attempt" and span["attributes"].get("yns.ai.result") == "ok"
    }
    traces = defaultdict(list)
    for span in spans:
        traces[span["trace"]].append(span)
    done, score_waits, report_waits, written, report_ends, finishes = [], [], [], [], [], []
    for trace in traces.values():
        finish = next((span for span in trace if span["name"] == FINISH and span["status"] == 200), None)
        if finish is None:
            continue
        finishes.append(finish["start"])
        worked = [span for span in trace if span["id"] in called and span["status"] == 200]
        scores = [span for span in worked if span["name"] == SCORE]
        reports = [span for span in worked if span["name"] == REPORT]
        done += scores + reports
        score_waits += [span["start"] - finish["start"] for span in scores]
        if reports:
            scored = max((called[span["id"]] for span in scores), default=finish["start"])
            report_waits.append(reports[0]["start"] - scored)
            written.append(reports[-1]["end"] - finish["start"])
            report_ends.append(reports[-1]["end"])
    starts = sorted(span["start"] for span in done)
    # In a burst the queue has work for all of this time. The tail, when it is empty, is left out.
    between = starts[-1] - starts[0] if len(starts) > 1 else 0.0
    elapsed = max(report_ends) - min(finishes) if report_ends else 0.0
    return {
        "finishes": len(finishes),
        "reports_written": len(report_ends),
        "tasks_done": len(done),
        "tasks_per_minute_first_to_last_start": round((len(starts) - 1) * 60 / between, 1) if between else None,
        "reports_per_minute": round(len(report_ends) * 60 / elapsed, 1) if elapsed else None,
        "score_wait_ms": _ms(score_waits),
        "report_wait_ms": _ms(report_waits),
        "finish_to_written_ms": _ms(written),
    }


def timeline(spans: list[dict[str, Any]]) -> list[list[Any]]:
    """Every request to the worker: kind, when its interview was finished, start, end, instance, status."""
    finished = {span["trace"]: span["start"] for span in spans if span["name"] == FINISH and span["status"] == 200}
    numbers: dict[str, int] = {}
    return [
        [
            "score" if span["name"] == SCORE else "report",
            round(finished[span["trace"]], 2) if span["trace"] in finished else None,
            round(span["start"], 2), round(span["end"], 2),
            numbers.setdefault(span["instance"], len(numbers) + 1), span["status"],
        ]
        for span in spans if span["name"] in (SCORE, REPORT)
    ]


def _seconds(entry: dict[str, Any], start: datetime) -> float:
    return datetime.fromisoformat(entry["timestamp"]).timestamp() - start.timestamp()


def _service_name(entry: dict[str, Any]) -> str:
    return entry.get("resource", {}).get("labels", {}).get("service_name", "?")


def _starts(entries: list[dict[str, Any]], start: datetime) -> list[dict[str, Any]]:
    """When Cloud Run started each instance, and how long until it could take requests."""
    ready = {}
    for entry in entries:
        if "STARTUP" in entry.get("textPayload", "") and "succeeded" in entry["textPayload"]:
            ready.setdefault((entry.get("labels") or {}).get("instanceId"), _seconds(entry, start))
    started = []
    for entry in entries:
        text = entry.get("textPayload", "")
        if "Starting new instance" not in text:
            continue
        at = _seconds(entry, start)
        up = ready.get((entry.get("labels") or {}).get("instanceId"))
        started.append({
            "service": _service_name(entry), "second": round(at, 1),
            "reason": text.partition("Reason: ")[2].split(" ")[0],
            "ready_after_seconds": round(up - at, 1) if up is not None else None,
        })
    return started


def _by_minute(
    series: list[dict[str, Any]], start: datetime, labels: list[str], scale: int = 1
) -> list[list[Any]]:
    """Rows of the labels' values, the second and the value, summed over everything else."""
    totals: Counter = Counter()
    for one in series:
        known = {**one.get("resource", {}).get("labels", {}), **one.get("metric", {}).get("labels", {})}
        for point in one.get("points", []):
            at = datetime.fromisoformat(point["interval"]["endTime"]).timestamp() - start.timestamp()
            value = point["value"]
            totals[(*(known.get(label, "") for label in labels), round(at))] += round(
                float(value.get("int64Value", value.get("doubleValue", 0))) * scale
            )
    return [[*key, value] for key, value in sorted(totals.items())]


def collect(google: Any, run: dict[str, Any]) -> dict[str, Any]:
    start = datetime.fromisoformat(run["settings"]["started (UTC)"])
    end = datetime.fromisoformat(run["settings"]["ended (UTC)"]) + timedelta(seconds=10)
    services = " OR ".join(f'"{name}"' for name in SERVICES)
    during = (
        f'resource.type="cloud_run_revision" AND resource.labels.service_name=({services}) '
        f'AND timestamp>="{start.isoformat()}" AND timestamp<="{end.isoformat()}"'
    )
    spans = read_spans(google.entries(
        f'{during} AND jsonPayload.event="trace_span" '
        'AND (jsonPayload.kind="SERVER" OR jsonPayload.name="gemini.attempt")'
    ), start)
    # The extra seconds are for late log lines. The next run's check can start within them.
    length = (datetime.fromisoformat(run["settings"]["ended (UTC)"]) - start).total_seconds() + 1
    spans = [span for span in spans if 0 <= span["start"] <= length]
    if not spans:
        raise CollectError(f"No trace lines for {run['label']}. Is TRACING=log on both services?")
    work = _work(spans)
    finish = run["result"]["endpoints"].get("finish", {"requests": 0, "errors": {}})
    expected = finish["requests"] - sum(finish["errors"].values())
    if work["finishes"] < expected:
        raise CollectError(
            f"{run['label']}: the logs show {work['finishes']} of {expected} finishes. "
            "They may be late, so try again in some minutes, or tracing is off in the API."
        )
    refused = google.entries(
        f'{during} AND logName="projects/{PROJECT}/logs/run.googleapis.com%2Frequests" '
        'AND (httpRequest.status=429 OR httpRequest.status>=500)'
    )
    system = google.entries(f'{during} AND logName="projects/{PROJECT}/logs/run.googleapis.com%2Fvarlog%2Fsystem"')
    unusual = " OR ".join(f'"{name}"' for name in EVENTS)
    events = google.entries(f"{during} AND jsonPayload.event=({unusual})")
    window = (start.isoformat(), (end + timedelta(minutes=1)).isoformat())
    return {
        "label": run["label"],
        "timeline": timeline(spans),
        "work": work,
        "services": {
            service: _service(
                [s for s in spans if s["service"] == service and s["name"] != "gemini.attempt"],
                [s for s in spans if s["service"] == service and s["name"] == "gemini.attempt"],
            )
            for service in SERVICES
        },
        # Cloud Run's own refusals never reach the app, so only these lines show them.
        "refused_or_failed": {
            f"{service} {status}": number for (service, status), number in sorted(Counter(
                (_service_name(entry), entry.get("httpRequest", {}).get("status", 0)) for entry in refused
            ).items())
        },
        "events": dict(sorted(Counter(entry["jsonPayload"]["event"] for entry in events).items())),
        "instance_starts": _starts(system, start),
        "instance_count": {
            # Idle instances of the run before stay for minutes, under their own revision.
            "columns": ["service", "revision", "state", "second", "instances"],
            "rows": _by_minute(
                google.series("run.googleapis.com/container/instance_count", *window), start,
                ["service_name", "revision_name", "state"],
            ),
        },
        "queue_depth": {
            "columns": ["queue", "second", "tasks"],
            "rows": _by_minute(google.series("cloudtasks.googleapis.com/queue/depth", *window), start, ["queue_id"]),
        },
        "database_cpu": {
            "columns": ["database", "second", "percent"],
            "rows": _by_minute(
                google.series("cloudsql.googleapis.com/database/cpu/utilization", *window), start,
                ["database_id"], scale=100,
            ),
        },
    }


def to_markdown(found: dict[str, Any]) -> str:
    def spread(values: dict[str, int] | None) -> str:
        return "-" if values is None else " / ".join(str(values[key]) for key in ("p50", "p95", "max"))

    work = found["work"]
    lines = [
        f"# Server side: {found['label']}", "", "Milliseconds are p50 / p95 / max.", "",
        f"- Reports written: {work['reports_written']} of {work['finishes']} finishes, {work['reports_per_minute']} a minute. "
        "Those that the sweep queued again are not in this count",
        f"- Tasks: {work['tasks_done']}, {work['tasks_per_minute_first_to_last_start']} a minute from the first start to the last",
        f"- An answer waited for its score: {spread(work['score_wait_ms'])}",
        f"- A report waited after the last score: {spread(work['report_wait_ms'])}",
        f"- Finish to report written: {spread(work['finish_to_written_ms'])}",
        f"- Refused or failed: {', '.join(f'{n} x {name}' for name, n in found['refused_or_failed'].items()) or 'none'}",
        f"- Logged by the app: {', '.join(f'{n} x {name}' for name, n in found['events'].items()) or 'nothing unusual'}",
    ]
    for service, stats in found["services"].items():
        lines += [
            "", f"## {service}", "",
            f"- Instances that got requests: {len(stats['instances'])}, first at second "
            f"{', '.join(str(one['first_request_second']) for one in stats['instances']) or '-'}",
            f"- Most requests at once: {stats['most_at_once']} in all, "
            f"{max((one['most_at_once'] for one in stats['instances']), default=0)} in one instance",
            f"- Wait for a thread: {spread(stats['thread_wait_ms'])}. Most threads in use: {stats['most_threads_in_use']}",
            f"- Time in Gemini: {spread(stats['ai_ms'])}. Most calls at once: {stats['most_ai_calls_at_once']}. "
            f"Calls: {', '.join(f'{n} x {name}' for name, n in stats['ai_calls'].items()) or 'none'}",
            "", "| request | count | statuses | ms |", "| --- | --- | --- | --- |",
        ]
        lines += [
            f"| {name} | {one['count']} | {', '.join(f'{n} x {status}' for status, n in one['statuses'].items())} "
            f"| {spread(one['ms'])} |"
            for name, one in stats["requests"].items()
        ]
    missing = [name for name in ("instance_count", "queue_depth", "database_cpu") if not found[name]["rows"]]
    if missing:
        lines += ["", f"**Google returned no metrics for: {', '.join(missing)}.** To try again, use --again."]
    if cpu := [row[-1] for row in found["database_cpu"]["rows"]]:
        lines += ["", f"Database processor, one point a minute: {', '.join(f'{percent}%' for percent in cpu)}"]
    lines += ["", "## Instances started", ""]
    lines += [
        f"- {one['service']} at second {one['second']}, {one['reason']}, ready after {one['ready_after_seconds']} s"
        for one in found["instance_starts"]
    ] or ["None."]
    return "\n".join(lines) + "\n"


def main(arguments: list[str] | None = None, google: Any = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, choices=[PROJECT])
    parser.add_argument("--runs", type=Path, default=RUNS, help="the folder with the load client's files")
    parser.add_argument("--again", action="store_true", help="read finished runs too, and replace their files")
    parser.add_argument("--only", default="", help="only runs whose name starts with this")
    parser.add_argument("--timelines", type=Path, default=API_DIR / ".local-logs", help="folder for each task's times")
    options = parser.parse_args(arguments)
    runs = [path for path in sorted(options.runs.glob(f"{options.only}*.json")) if not path.name.endswith(".server.json")]
    if not runs:
        sys.exit(f"No runs in {options.runs}.")
    try:
        google = google or Google()
        for path in runs:
            saved = path.with_suffix(".server.json")
            if saved.exists() and not options.again:
                continue
            print(f"Reading {path.stem}", flush=True)
            found = collect(google, json.loads(path.read_text()))
            path.with_suffix(".server.md").write_text(to_markdown(found))
            # Long, and only for finding out why a run was slow, so git ignores its folder.
            options.timelines.mkdir(parents=True, exist_ok=True)
            (options.timelines / f"{path.stem}.timeline.json").write_text(json.dumps(found.pop("timeline")))
            saved.write_text(json.dumps(found, indent=1) + "\n")
    except CollectError as error:
        sys.exit(str(error))
    print(f"Done. The results are in {options.runs}")


if __name__ == "__main__":
    main()
