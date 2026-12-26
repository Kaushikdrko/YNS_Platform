"""``python -m demo.traces --gcloud``: one trace, out of what ``gcloud logging read`` prints."""

import io
import json

import pytest

from demo import traces

MS = 1_000_000


def span(trace_id, span_id, parent, service, name, start_ms, duration_ms, **attributes):
    """An entry as Cloud Logging returns it: every number may be a float."""
    return {"severity": "INFO", "jsonPayload": {
        "event": "trace_span", "trace_id": trace_id, "span_id": span_id,
        "parent_span_id": parent, "service": service, "name": name,
        "start_ns": float(1_800_000_000_000 * MS + start_ms * MS),
        "duration_ms": duration_ms, "attributes": attributes,
    }}


ENTRIES = [
    # Newest first, as gcloud prints them.
    span("short", "s1", None, "yns-api", "GET /api/sessions/", 9000, 40),
    {"textPayload": "Uvicorn running"},
    {"httpRequest": {"status": 200}},
    {"jsonPayload": {"severity": "INFO", "event": "request", "request_id": "r"}},
    span("long", "c", "b", "yns-worker", "gemini.attempt", 2100, 700, **{"yns.ai.result": "ok"}),
    span("long", "b", "a", "yns-worker", "POST /tasks/score", 2000, 900.0, **{"http.status_code": 200.0}),
    span("long", "a", None, "yns-api", "POST /api/sessions/{session_id}/finish", 0, 150,
         **{"yns.thread_wait_ms": 12.0}),
]


@pytest.fixture
def run(monkeypatch, capsys):
    def run(*arguments, entries=ENTRIES):
        monkeypatch.setattr("sys.argv", ["traces", "--gcloud", "-", *arguments])
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(entries)))
        traces.main()
        return capsys.readouterr().out

    return run


def test_the_longest_trace_is_shown_as_a_tree_with_offsets(run):
    note, header, *lines = run().splitlines()

    assert "clock" in note
    assert header == "trace long"
    assert lines == [
        "        0 ms    [yns-api] POST /api/sessions/{session_id}/finish  150 ms  thread wait 12 ms",
        "     2000 ms      [yns-worker] POST /tasks/score  900 ms  200",
        "     2100 ms        [yns-worker] gemini.attempt  700 ms  ok",
    ]


def test_a_trace_can_be_chosen_by_its_id_from_a_file(monkeypatch, capsys, tmp_path):
    path = tmp_path / "log.json"
    path.write_text(json.dumps(ENTRIES))
    monkeypatch.setattr("sys.argv", ["traces", "--gcloud", str(path), "--trace", "short"])

    traces.main()

    out = capsys.readouterr().out
    assert "trace short" in out and "GET /api/sessions/" in out and "trace long" not in out


def test_a_missing_span_is_said_and_its_children_are_kept(run):
    without_the_worker_request = [
        entry for entry in ENTRIES if entry.get("jsonPayload", {}).get("span_id") != "b"
    ]

    out = run(entries=without_the_worker_request)

    assert "gemini.attempt  700 ms  ok  (its parent span is missing)" in out


def test_no_spans(run):
    assert run(entries=[]).strip() == "No such trace in these log entries."
