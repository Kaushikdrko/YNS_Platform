import json

import pytest

from scripts.ai_baseline import format_summary, percentile, read_events, summarize


def attempt(task, request_id, elapsed=1000, **changes):
    return {
        "event": "ai_attempt", "request_id": request_id, "task": task,
        "model": "gemini-3.5-flash-lite", "duration_ms": elapsed, "elapsed_ms": elapsed,
        "result": "ok", "will_retry": False, "input_tokens": 1_000_000,
        "output_tokens": 100_000, "thought_tokens": 100_000, **changes,
    }


def session(event, request_id, session_id="s1"):
    return {"event": event, "request_id": request_id, "session_id": session_id}


def test_percentiles_are_measured_values():
    assert percentile([5, 1, 4, 2, 3], 50) == 3
    assert percentile(list(range(1, 101)), 95) == 95
    assert percentile([7], 95) == 7


def test_times_tokens_and_cost_per_session():
    events = [
        attempt("plan_session", "r1"),
        session("session_created", "r1"),
        session("session_request", "r2"),
        attempt("evaluate_answer", "r2", elapsed=2000, will_retry=True, result="timeout",
                input_tokens=None, output_tokens=None, thought_tokens=None),
        attempt("evaluate_answer", "r2", elapsed=5000, duration_ms=2000),
        session("session_request", "r3"),
        attempt("write_report", "r3"),
        # Never finished, so not a whole session.
        attempt("plan_session", "r4"),
        session("session_created", "r4", "s2"),
        attempt("parse_resume", "r5"),
    ]

    summary = summarize(events, location="global")

    scoring = summary["tasks"]["evaluate_answer"]
    assert (scoring["calls"], scoring["attempts"], scoring["failed"]) == (1, 2, 0)
    assert scoring["p50_ms"] == 5000
    # 0.30 for input and 0.50 for output and thinking, three times.
    assert summary["sessions"]["complete"] == 1
    assert summary["sessions"]["mean_cost"] == pytest.approx(2.4)
    assert summary["attempts_outside_sessions"] == 1
    assert summary["attempts_without_tokens"] == 1
    assert summarize(events)["sessions"]["mean_cost"] == pytest.approx(2.64)
    assert "p95 $2.40000" in format_summary(summary, "global")


def test_an_unpriced_model_is_unknown_not_free():
    summary = summarize([attempt("plan_session", "r1", model="another-model")])

    assert summary["tasks"]["plan_session"]["cost"] is None


def test_other_lines_and_prefixes_are_tolerated():
    lines = ["INFO: started", "{not json", "12:00 api | " + json.dumps(attempt("plan_session", "r1"))]

    assert [event["task"] for event in read_events(lines)] == ["plan_session"]
