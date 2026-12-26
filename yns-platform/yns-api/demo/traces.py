"""``python -m demo.traces``: the latest requests as trees, read from the trace files.

One tree joins the API, the worker and the AI calls. The files hold no student text
(see app/tracing.py), so neither does this.

``--gcloud FILE`` (``-`` for stdin) reads ``gcloud logging read ... --format=json``
instead, from services with ``TRACING=log``, and shows the longest trace or ``--trace ID``.
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

FOLDER = Path("/traces")


def read_spans(folder: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for path in sorted(folder.glob("*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
        # The last line may still be being written.
        if line.endswith("}")
    ]


def read_log_entries(text: str) -> list[dict[str, Any]]:
    """The spans among the entries that ``gcloud logging read --format=json`` prints."""
    payloads = [entry.get("jsonPayload") for entry in json.loads(text or "[]")]
    return [payload for payload in payloads if payload and payload.get("event") == "trace_span"]


def trees(
    spans: list[dict[str, Any]],
    *,
    route: str = "",
    last: int = 5,
    database: bool = False,
    trace_id: str = "",
    longest: bool = False,
) -> Iterator[str]:
    """The newest ``last`` traces that touch ``route``, oldest first.

    ``trace_id`` keeps only that trace. ``longest`` shows only the one that took
    longest from its first start to its last end.
    """
    traces = defaultdict(list)
    for span in spans:
        traces[span["trace_id"]].append(span)
    chosen = [
        trace for trace in traces.values()
        if any(route in span["name"] for span in trace) and not _is_health_check(trace)
        and (not trace_id or trace[0]["trace_id"] == trace_id)
    ]
    chosen.sort(key=lambda trace: min(span["start_ns"] for span in trace))
    if longest and chosen:
        chosen = [max(chosen, key=_elapsed_ms)]
    for trace in chosen[-last:]:
        yield "\n".join(_lines(trace, database))


def _is_health_check(trace: list[dict[str, Any]]) -> bool:
    return all(span["name"].endswith("/health") for span in trace)


def _elapsed_ms(trace: list[dict[str, Any]]) -> float:
    ends = [span["start_ns"] / 1e6 + span["duration_ms"] for span in trace]
    return max(ends) - min(span["start_ns"] for span in trace) / 1e6


def _lines(trace: list[dict[str, Any]], database: bool) -> Iterator[str]:
    start = min(span["start_ns"] for span in trace)
    known = {span["span_id"] for span in trace}
    children = defaultdict(list)
    for span in sorted(trace, key=lambda span: span["start_ns"]):
        # Cloud Logging may leave out a null field.
        parent = span.get("parent_span_id")
        children[parent if parent in known else None].append(span)

    yield f"trace {trace[0]['trace_id']}"
    waiting = [(span, 1) for span in reversed(children[None])]
    while waiting:
        span, depth = waiting.pop()
        inside = children[span["span_id"]]
        queries = [child for child in inside if _is_database(child)]
        if not database:
            inside = [child for child in inside if not _is_database(child)]
        if database or not _is_database(span):
            at = (span["start_ns"] - start) / 1e6
            parent = span.get("parent_span_id")
            lost = "  (its parent span is missing)" if parent and parent not in known else ""
            yield f"{at:>9.0f} ms  {'  ' * depth}{_describe(span, queries)}{lost}"
        waiting += [(child, depth + 1) for child in reversed(inside)]


def _is_database(span: dict[str, Any]) -> bool:
    return "db.system" in span["attributes"] or "db.system.name" in span["attributes"]


def _describe(span: dict[str, Any], queries: list[dict[str, Any]]) -> str:
    attributes = span["attributes"]
    parts = [f"[{span['service']}] {span['name']}", f"{span['duration_ms']:.0f} ms"]
    status = attributes.get("http.status_code") or attributes.get("http.response.status_code")
    # Cloud Logging may return a number as 200.0.
    notes = [int(status) if status else None, attributes.get("yns.ai.task"), attributes.get("yns.ai.result"),
             attributes.get("yns.db.table")]
    parts += [str(note) for note in notes if note]
    wait = attributes.get("yns.thread_wait_ms")
    if wait is not None:
        parts.append(f"thread wait {wait:.0f} ms")
    if queries:
        parts.append(f"{len(queries)} database steps, {sum(query['duration_ms'] for query in queries):.0f} ms")
    return "  ".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--route", default="", help="only traces with this in a name, such as finish")
    parser.add_argument("--last", type=int, default=5, help="how many traces, from the files")
    parser.add_argument("--gcloud", metavar="FILE", help="JSON from gcloud logging read, or - for stdin")
    parser.add_argument("--trace", default="", help="only the trace with this ID")
    parser.add_argument("--database", action="store_true", help="show each database step")
    parser.add_argument("--folder", type=Path, default=FOLDER)
    options = parser.parse_args()
    if options.gcloud:
        source = sys.stdin if options.gcloud == "-" else open(options.gcloud, encoding="utf-8")
        with source:
            spans = read_log_entries(source.read())
        empty = "No such trace in these log entries."
    else:
        spans = read_spans(options.folder)
        empty = "No traces yet. Open a page or finish an interview, then try again."
    found = list(trees(
        spans, route=options.route, last=options.last, database=options.database,
        trace_id=options.trace, longest=bool(options.gcloud),
    ))
    if options.gcloud and found:
        print("Times are from the start of the trace. Each host has its own clock, so they can be a little off.")
    print("\n\n".join(found) or empty)


if __name__ == "__main__":
    main()
