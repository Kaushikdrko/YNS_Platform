"""``python -m demo.traces``: the latest requests as trees, read from the trace files.

One tree joins the API, the worker and the AI calls. The files hold no student text
(see app/tracing.py), so neither does this.
"""

import argparse
import json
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


def trees(spans: list[dict[str, Any]], *, route: str = "", last: int = 5, database: bool = False) -> Iterator[str]:
    """The newest ``last`` traces that touch ``route``, oldest first."""
    traces = defaultdict(list)
    for span in spans:
        traces[span["trace_id"]].append(span)
    chosen = [
        trace for trace in traces.values()
        if any(route in span["name"] for span in trace) and not _is_health_check(trace)
    ]
    chosen.sort(key=lambda trace: min(span["start_ns"] for span in trace))
    for trace in chosen[-last:]:
        yield "\n".join(_lines(trace, database))


def _is_health_check(trace: list[dict[str, Any]]) -> bool:
    return all(span["name"].endswith("/health") for span in trace)


def _lines(trace: list[dict[str, Any]], database: bool) -> Iterator[str]:
    start = min(span["start_ns"] for span in trace)
    known = {span["span_id"] for span in trace}
    children = defaultdict(list)
    for span in sorted(trace, key=lambda span: span["start_ns"]):
        parent = span["parent_span_id"]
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
            yield f"{at:>9.0f} ms  {'  ' * depth}{_describe(span, queries)}"
        waiting += [(child, depth + 1) for child in reversed(inside)]


def _is_database(span: dict[str, Any]) -> bool:
    return "db.system" in span["attributes"] or "db.system.name" in span["attributes"]


def _describe(span: dict[str, Any], queries: list[dict[str, Any]]) -> str:
    attributes = span["attributes"]
    parts = [f"[{span['service']}] {span['name']}", f"{span['duration_ms']:.0f} ms"]
    status = attributes.get("http.status_code") or attributes.get("http.response.status_code")
    notes = [status, attributes.get("yns.ai.task"), attributes.get("yns.ai.result"),
             attributes.get("yns.db.table")]
    parts += [str(note) for note in notes if note]
    if queries:
        parts.append(f"{len(queries)} database steps, {sum(query['duration_ms'] for query in queries):.0f} ms")
    return "  ".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--route", default="", help="only traces with this in a name, such as finish")
    parser.add_argument("--last", type=int, default=5, help="how many traces")
    parser.add_argument("--database", action="store_true", help="show each database step")
    parser.add_argument("--folder", type=Path, default=FOLDER)
    options = parser.parse_args()
    found = list(trees(read_spans(options.folder), route=options.route, last=options.last, database=options.database))
    print("\n\n".join(found) or "No traces yet. Open a page or finish an interview, then try again.")


if __name__ == "__main__":
    main()
