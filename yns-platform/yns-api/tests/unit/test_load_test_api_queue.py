"""Queue mode of the API load test: the parts that need no port and no Postgres."""

import asyncio
import base64
import json
import time
from dataclasses import replace

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import NullPool

from app import worker
from app.api.reports import service as reports
from app.api.sessions import scoring
from app.database import Base, SessionLocal
from app.main import app
from app.services import gemini_client, scoring_queue
from scripts import load_test_api as load_test
from scripts import load_test_api_provider as provider_module
from scripts import load_test_api_recovery as recovery
from scripts import load_test_api_results as results
from scripts import load_test_api_scenario as scenario
from scripts import load_test_api_worker as child_worker
from scripts.load_test_api_server import child_environment, replace_sign_in
from scripts.load_test_api_tasks import QueueSettings, TaskQueue, read_queue_settings
from tests.sqlite_tables import create_tables


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kwargs):
    return "JSON"


FAST = QueueSettings(
    max_concurrent=10, per_second=1000, max_attempts=3, min_backoff=0.01, max_backoff=0.05,
    max_doublings=4, request_timeout=5, sweep_seconds=1000, worker_concurrency=10,
)


def _task(path="/tasks/score", body=None):
    return {"httpRequest": {
        "url": f"http://worker.invalid{path}",
        "headers": {"Content-Type": "application/json", "traceparent": "00-abc"},
        "body": base64.b64encode(json.dumps(body or {"n": 1}).encode()).decode(),
    }}


def _deliver(handler, tasks, settings=FAST, **options):
    queue = TaskQueue(settings, transport=httpx.MockTransport(handler), **options)
    queue.worker_url = "http://worker"
    queue.start()
    try:
        for task in tasks:
            queue.add(task)
        assert queue.wait_idle(10, quiet=0.05)
        return queue.counts()
    finally:
        queue.close()


def test_the_queue_settings_come_from_terraform():
    settings = read_queue_settings()

    assert (settings.max_concurrent, settings.per_second, settings.max_attempts) == (10, 5, 6)
    assert (settings.request_timeout, settings.sweep_seconds) == (90, 120)
    assert settings.worker_concurrency == 10
    assert [settings.backoff(retry) for retry in range(1, 8)] == [10, 20, 40, 80, 160, 300, 300]


def test_a_task_is_sent_again_until_it_gets_a_2xx():
    seen = []

    def handler(request):
        seen.append((str(request.url), request.headers["traceparent"], json.loads(request.content)))
        if len(seen) == 1:
            raise httpx.RemoteProtocolError("dropped")
        return httpx.Response(503 if len(seen) == 2 else 200)

    counts = _deliver(handler, [_task(body={"session_id": "s"})])

    assert seen == [("http://worker/tasks/score", "00-abc", {"session_id": "s"})] * 3
    assert (counts["sent"], counts["retried"], counts["abandoned"]) == (1, 2, 0)


def test_a_task_is_given_up_after_its_last_attempt():
    counts = _deliver(lambda _request: httpx.Response(503), [_task()])

    assert (counts["retried"], counts["abandoned"]) == (2, 1)


def test_tasks_can_be_delivered_twice_or_not_at_all():
    seen = []

    def handler(request):
        seen.append(request.url.path)
        return httpx.Response(200)

    twice = _deliver(handler, [_task(), _task()], duplicate_share=1.0)
    assert len(seen) == 4 and twice["delivered_twice"] == 2

    seen.clear()
    tasks = [_task(), _task(), _task("/tasks/write-report")]
    first = _deliver(handler, tasks, drop_first=("/tasks/score",))
    assert sorted(seen) == ["/tasks/score", "/tasks/write-report"] and first["dropped"] == 1

    seen.clear()
    assert _deliver(handler, [_task()], drop_share=1.0)["dropped"] == 1 and not seen


def test_no_more_than_the_cap_are_delivered_at_once():
    running = most = 0

    async def handler(_request):
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.05)
        running -= 1
        return httpx.Response(200)

    _deliver(handler, [_task() for _ in range(8)], replace(FAST, max_concurrent=3))

    assert most == 3


def test_dispatches_keep_to_the_rate():
    started = time.monotonic()

    _deliver(lambda _r: httpx.Response(200), [_task() for _ in range(6)], replace(FAST, per_second=20))

    assert time.monotonic() - started >= 0.25


def test_the_queue_calls_the_sweep_on_schedule():
    def handler(request):
        assert request.url.path == "/tasks/sweep"
        return httpx.Response(200, json={"requeued": 2, "gave_up": 0})

    queue = TaskQueue(replace(FAST, sweep_seconds=0.02), transport=httpx.MockTransport(handler))
    queue.worker_url = "http://worker"
    queue.start()
    try:
        deadline = time.monotonic() + 5
        while queue.counts()["sweeps"] < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        queue.close()

    assert queue.counts()["sweeps"] >= 2 and queue.counts()["swept"] >= 4


def test_only_queue_mode_changes_the_child_environment(tmp_path):
    direct = child_environment("url", scratch_dir=str(tmp_path))
    queued = child_environment("url", scratch_dir=str(tmp_path), queue=True, gemini_cap=10)

    assert direct["SCORING_MODE"] == "direct" and "GEMINI_MAX_CONCURRENT" not in direct
    assert queued["SCORING_MODE"] == "queue" and queued["GEMINI_MAX_CONCURRENT"] == "10"
    assert "cloudtasks" not in "".join(queued.values())


def test_shares_need_queue_mode():
    with pytest.raises(SystemExit):
        load_test.parse_options(["--drop-share", "0.1"])
    assert load_test.parse_options([]).mode == "direct"


def test_repeated_calls_are_counted_for_each_answer_and_report():
    calls = results.count_provider_calls(
        ["score:a:5:1", "score:a:5:1", "score:b:5:1", "report:a", "other"]
    )

    assert calls == {
        "answer_calls": 3, "answers_called": 2, "answer_repeats": 1,
        "report_calls": 1, "reports_called": 1, "report_repeats": 0, "other_calls": 1,
    }


def test_a_queue_run_times_reports_from_the_status_and_says_it_is_a_stand_in():
    peaks = {"threads_in_use": 1, "threads_waiting": 0, "db_connections": 1, "provider_calls": 0}
    samples = [
        scenario.Sample("finish", 3.0, 0.5, 0.0, 200),
        scenario.Sample("report check", 3.5, 0.1, 0.0, 404),
        scenario.Sample("status", 5.0, 0.1, 0.09, 200, woke=0.01, connected=0.07),
    ]
    run = results.summarize_run(1, samples, [2.1], peaks, warmup=3, window=12, report_ends=[13.0])
    level = results.summarize_level(1, [run])
    run.update(
        run=1, worker_peaks=peaks, drained=True,
        calls=results.count_provider_calls(["score:a:5:1", "report:a"]),
        tasks=TaskQueue(FAST).counts(),
    )
    text_ = results.to_markdown({
        "label": "x", "environment": {}, "settings": {}, "runs": [run], "levels": [level],
        "stall": results.find_stall([level]),
        "queue": {"source": "infra/", "api_cap": 20, "worker_cap": 10},
    })

    assert run["errors"]["report check"] == {}
    assert run["reports_per_second"] == 0.1
    assert run["late_parts_ms"] == {"waking": 10, "connecting": 60, "writing": 20}
    assert level["endpoints"]["status"]["samples"] == 1
    assert "Cloud Tasks and Gemini were stand-ins" in text_
    assert "| 1 | 1 | 1 / 1 / 0 | 1 / 1 / 0 | 0 of 20 | 0 of 10 |" in text_


def test_a_recovery_check_needs_one_of_everything_and_the_expected_repeats():
    check = recovery.CHECKS[0]
    good = recovery.Saved(scenario.QUESTIONS, scenario.QUESTIONS, 1, "ready", [])
    calls = results.count_provider_calls(["score:a:5:1", "score:a:5:1", "report:a"])

    assert recovery.problems(check, good, calls, True) == []
    for bad in (good._replace(scored=5), good._replace(reports=0), good._replace(unscored=[5])):
        assert recovery.problems(check, bad, calls, True)
    assert recovery.problems(check, good, results.count_provider_calls(["report:a"]), True)


@pytest.fixture
def database(monkeypatch, tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'load.db'}", poolclass=NullPool,
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    with engine.begin() as connection:
        create_tables(connection)
        for name in ("app_users", "career_profiles", "resumes", "job_postings"):
            columns = ", ".join(column.name for column in Base.metadata.tables[name].columns)
            connection.execute(text(f"create table {name} ({columns})"))
    monkeypatch.setitem(SessionLocal.kw, "bind", engine)
    yield engine
    engine.dispose()


@pytest.fixture
def launchers(monkeypatch):
    """What the two launchers replace, restored afterwards, with a fake provider."""
    monkeypatch.setattr(scoring_queue, "settings", replace(
        scoring_queue.settings, scoring_mode="queue",
        scoring_queue="projects/p/locations/local/queues/scoring",
        scoring_worker_url="http://worker.invalid", scoring_caller_account="caller@example.org",
    ))
    monkeypatch.setattr(app, "dependency_overrides", {})
    for owner, name in (
        (scoring_queue, "_get_session"), (scoring, "score_queued_answer"), (scoring, "save_score"),
        (reports, "write_queued_report"), (reports, "write_report"),
    ):
        monkeypatch.setattr(owner, name, getattr(owner, name))
    replace_sign_in(app)
    fake = provider_module.FakeProvider(time_scale=0)
    monkeypatch.setattr(gemini_client, "_client", fake)
    return fake


@pytest.mark.parametrize("duplicate_share", [0.0, 1.0])
def test_students_get_their_reports_through_the_queue_and_the_real_worker(
    database, launchers, monkeypatch, duplicate_share
):
    monkeypatch.setattr(scenario, "FIRST_CHECK_SECONDS", 0.05)
    queue = TaskQueue(
        replace(FAST, max_attempts=6), transport=httpx.ASGITransport(app=worker.app),
        duplicate_share=duplicate_share,
    )
    queue.worker_url = "http://worker"
    messages = []

    def emit(message):
        messages.append(message)
        if "task" in message:
            queue.add(message["task"])

    child_worker.send_tasks_to_parent(emit)
    child_worker.count_calls(launchers, emit)
    students = scenario.seed_students(database, finishers=2, savers=0)
    events = [scenario.Event(0.0, "finish", 0), scenario.Event(0.0, "finish", 1)]
    ended = []

    async def drive():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api") as http:
            client = scenario.Client(http)
            waits = await scenario.run_schedule(
                client, events, students, scenario.poll_for_report, ended
            )
            return client.samples, waits

    queue.start()
    try:
        samples, waits = asyncio.run(drive())
        assert queue.wait_idle(10, quiet=0.1)
        counts = queue.counts()
    finally:
        queue.close()

    calls = results.count_provider_calls(
        [message["subject"] for message in messages if message.get("event") == "call"]
    )
    assert len(waits) == 2 and len(ended) == 2
    assert {s.endpoint for s in samples} == {
        "finish", "report check", "status", "session", "report read"
    }
    assert (calls["answers_called"], calls["reports_called"], calls["other_calls"]) == (2, 2, 0)
    assert counts["abandoned"] == 0 and counts["sent"] >= 4
    for finisher in students.finishers:
        saved = recovery.saved_state(database, finisher.session_id)
        assert saved.scored == saved.answers and (saved.reports, saved.job) == (1, "ready")


def test_a_hold_stops_the_worker_once_at_the_named_point(launchers):
    messages, blocked = [], []
    child_worker.count_calls(
        launchers, messages.append, "call:score", block=lambda: blocked.append(True)
    )
    from app.core.schemas.report import NewSessionReport

    config = type("Config", (), {"response_schema": NewSessionReport})
    child_worker._subject.set("report:s")
    launchers.generate_content(config=config)
    assert not blocked

    child_worker._subject.set("score:s:5:1")
    launchers.generate_content(config=config)
    launchers.generate_content(config=config)

    assert blocked == [True]
    assert messages.count({"event": "holding", "at": "call:score"}) == 1
