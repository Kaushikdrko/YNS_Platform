"""What the collector makes of Google's logs and metrics, with made-up ones."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from scripts import staging_collect, staging_plan

START = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)


def _span(trace, number, service, name, start, end, *, parent=None, status=200, instance="i1", **attributes):
    payload = {
        "event": "trace_span", "trace_id": trace, "span_id": number, "parent_span_id": parent,
        "service": service, "name": name, "start_ns": (START.timestamp() + start) * 1e9,
        "duration_ms": (end - start) * 1000, "attributes": attributes,
    }
    if name != "gemini.attempt":
        # Cloud Logging may return a number as 200.0.
        payload["attributes"]["http.status_code"] = float(status)
    return {"jsonPayload": payload, "labels": {"instanceId": instance}}


def _ai(trace, number, start, end, parent, task, instance="i1"):
    return _span(
        trace, number, "yns-worker", "gemini.attempt", start, end, parent=parent, instance=instance,
        **{"yns.ai.task": task, "yns.ai.result": "ok"},
    )


ENTRIES = [
    _span("t1", "a", "yns-api", staging_collect.FINISH, 1, 1.5, **{"yns.thread_wait_ms": 4, "yns.threads_in_use": 7}),
    _span("t1", "b", "yns-worker", staging_collect.SCORE, 2, 5),
    _ai("t1", "c", 2.1, 4.9, "b", "evaluate_answer"),
    # Delivered twice: this one was told to come back, and did no work.
    _span("t1", "d", "yns-worker", staging_collect.SCORE, 3, 3.1, status=503, instance="i2"),
    _span("t1", "e", "yns-worker", staging_collect.REPORT, 6, 8, instance="i2"),
    _ai("t1", "f", 6.1, 7.9, "e", "write_report", instance="i2"),
    # Not part of a finished interview.
    _span("t2", "g", "yns-api", "GET /api/sessions/", 1.2, 1.3),
    # The next run's check, a few seconds after this one ended.
    _span("t3", "h", "yns-api", staging_collect.FINISH, 35, 35.2),
    _span("t3", "i", "yns-worker", staging_collect.SCORE, 36, 38),
    _ai("t3", "j", 36.1, 37.9, "i", "evaluate_answer"),
    {"textPayload": "another line"},
]


class Logs:
    def __init__(self):
        self.filters = []

    def entries(self, filter_):
        self.filters.append(filter_)
        labels = {"service_name": "yns-worker"}
        if "trace_span" in filter_:
            return ENTRIES
        if "lease_replaced" in filter_:
            return [{"jsonPayload": {"event": "lease_replaced"}}] * 2
        if "requests" in filter_:
            return [{"resource": {"labels": labels}, "httpRequest": {"status": 503}}]

        def line(second, text):
            return {
                "timestamp": (START + timedelta(seconds=second)).strftime("%Y-%m-%dT%H:%M:%S.123456789Z"),
                "resource": {"labels": labels}, "labels": {"instanceId": "i2"}, "textPayload": text,
            }

        return [
            line(2, "Starting new instance. Reason: AUTOSCALING - more load."),
            line(8, "Default STARTUP TCP probe succeeded after 1 attempt."),
        ]

    def series(self, metric, _start, _end):
        points = [{"interval": {"endTime": "2026-12-26T10:01:00Z"}, "value": {"int64Value": "2"}}]
        if metric.endswith("cpu/utilization"):
            points[0]["value"] = {"doubleValue": 0.874}
            return [{"resource": {"labels": {"database_id": "db"}}, "points": points}]
        if metric.endswith("depth"):
            return [{"resource": {"labels": {"queue_id": "scoring"}}, "points": points}]
        return [
            {"resource": {"labels": {"service_name": "yns-worker", "revision_name": revision}},
             "metric": {"labels": {"state": "active"}}, "points": points}
            for revision in ("old", "new")
        ]


RUN = {"label": "test1-w2-1", "settings": {
    "started (UTC)": START.isoformat(), "ended (UTC)": (START + timedelta(seconds=30)).isoformat(),
}, "result": {"endpoints": {"finish": {"requests": 2, "errors": {"500": 1}}}}}


def test_an_interview_is_followed_through_the_queue():
    found = staging_collect.collect(Logs(), RUN)

    work = found["work"]
    assert (work["finishes"], work["reports_written"], work["tasks_done"]) == (1, 1, 2)
    assert work["score_wait_ms"]["p50"] == 1000 and work["report_wait_ms"]["p50"] == 1100
    assert work["finish_to_written_ms"]["p50"] == 7000
    assert work["tasks_per_minute_first_to_last_start"] == 15.0  # the second started 4 s after the first
    worker = found["services"]["yns-worker"]
    assert [one["first_request_second"] for one in worker["instances"]] == [2.0, 3.0]
    assert worker["most_at_once"] == 2
    assert worker["requests"][staging_collect.SCORE]["statuses"] == {"200": 1, "503": 1}
    assert found["services"]["yns-api"]["thread_wait_ms"]["max"] == 4
    assert found["refused_or_failed"] == {"yns-worker 503": 1}
    assert found["events"] == {"lease_replaced": 2}
    assert found["instance_starts"] == [
        {"service": "yns-worker", "second": 2.1, "reason": "AUTOSCALING", "ready_after_seconds": 6.0}
    ]
    assert found["instance_count"]["rows"] == [
        ["yns-worker", "new", "active", 60, 2], ["yns-worker", "old", "active", 60, 2],
    ]
    assert found["queue_depth"]["rows"] == [["scoring", 60, 2]]
    assert found["database_cpu"]["rows"] == [["db", 60, 87]]


def test_each_run_is_read_once(tmp_path):
    (tmp_path / "test1-w2-1.json").write_text(json.dumps(RUN))
    logs = Logs()

    def collect(*more):
        staging_collect.main([
            "--project", staging_collect.PROJECT, "--runs", str(tmp_path),
            "--timelines", str(tmp_path / "times"), *more,
        ], logs)

    collect()
    collect()
    assert len(logs.filters) == 4
    collect("--again", "--only", "test1")
    assert len(logs.filters) == 8
    with pytest.raises(SystemExit):
        collect("--again", "--only", "test2")
    assert "1 of 1 finishes" in (tmp_path / "test1-w2-1.server.md").read_text()
    assert "timeline" not in json.loads((tmp_path / "test1-w2-1.server.json").read_text())
    assert json.loads((tmp_path / "times" / "test1-w2-1.timeline.json").read_text()) == [
        ["score", 1.0, 2.0, 5.0, 1, 200], ["score", 1.0, 3.0, 3.1, 2, 503], ["report", 1.0, 6.0, 8.0, 2, 200],
    ]


def test_a_run_without_traces_is_not_saved(tmp_path, monkeypatch):
    (tmp_path / "x.json").write_text(json.dumps(RUN))
    logs = Logs()
    monkeypatch.setattr(logs, "entries", lambda _filter: [])
    with pytest.raises(SystemExit, match="TRACING"):
        staging_collect.main(["--project", staging_collect.PROJECT, "--runs", str(tmp_path)], logs)
    assert not (tmp_path / "x.server.json").exists()


def test_missing_finishes_are_not_saved_as_a_result():
    more = {**RUN, "result": {"endpoints": {"finish": {"requests": 5, "errors": {}}}}}
    with pytest.raises(staging_collect.CollectError, match="1 of 5"):
        staging_collect.collect(Logs(), more)


FAKE = {"FAKE_GEMINI": "true", "GEMINI_MODEL": "simulated"}


def _plan(address, *actions, project=staging_plan.PROJECT, env=FAKE):
    env = [{"name": name, "value": value} for name, value in env.items()]
    after = {"template": [{"containers": [{"env": env}]}]}
    return {
        "variables": {"project_id": {"value": project}},
        "resource_changes": [{"address": address, "change": {"actions": list(actions), "after": after}}],
    }


def test_a_plan_may_only_change_the_worker_and_the_queues():
    worker = "google_cloud_run_v2_service.worker"
    assert staging_plan.problems(_plan(worker, "update")) == []
    assert staging_plan.problems(_plan("google_service_account.worker", "no-op")) == []
    assert staging_plan.problems(_plan("google_cloud_tasks_queue.reports[0]", "create")) == []
    for plan in (
        _plan(worker, "delete", "create"),
        _plan("google_cloud_tasks_queue.reports[0]", "delete"),
        _plan("google_cloud_tasks_queue.scoring", "create"),
        _plan("google_project_iam_member.worker", "update"),
        _plan(worker, "update", project="yns-interview-platform"),
        _plan(worker, "update", env={**FAKE, "FAKE_GEMINI": "false"}),
        _plan(worker, "update", env={"GEMINI_MODEL": "gemini-3.5-flash-lite"}),
        {},
    ):
        assert staging_plan.problems(plan)
