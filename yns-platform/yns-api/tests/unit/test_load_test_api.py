"""The parts of the API load test that need no port and no Postgres."""

import asyncio
import contextlib
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import dotenv
import httpcore
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import NullPool

from app.database import Base, SessionLocal
from app.dependencies import get_current_claims
from app.main import app
from app.services import gemini_client
from scripts import load_test_api as load_test
from scripts import load_test_api_provider as provider_module
from scripts import load_test_api_results as results
from scripts import load_test_api_scenario as scenario
from scripts.load_test_api_server import child_environment, replace_sign_in
from tests.integration import local_db
from tests.sqlite_tables import create_tables

API_DIR = Path(__file__).resolve().parents[2]
SCHEDULE = {"seed": 7, "warmup": 3, "window": 12, "save_rate": 5, "history_rate": 2, "spread": 2}
PEAKS = {"threads_in_use": 1, "threads_waiting": 0, "db_connections": 1, "provider_calls": 0}


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kwargs):
    return "JSON"


@pytest.mark.parametrize(
    "address",
    [
        "postgresql+psycopg2://user:SECRET@10.0.0.5:55432/yns",
        # The Cloud SQL proxy listens on localhost too.
        "postgresql+psycopg2://user:SECRET@127.0.0.1:5432/yns",
        "postgresql+psycopg2://user:SECRET@localhost:55432/yns?host=10.0.0.5",
    ],
)
def test_other_databases_are_refused_by_the_test_and_its_child(monkeypatch, tmp_path, address):
    monkeypatch.setenv("TEST_DATABASE_URL", address)
    monkeypatch.setattr(local_db, "temporary_database", lambda _url: pytest.fail("connected"))
    monkeypatch.setattr(local_db, "connection_problem", lambda _url: pytest.fail("connected"))

    with pytest.raises(SystemExit) as stopped:
        load_test.main([])
    child = subprocess.run(
        [sys.executable, "-m", "scripts.load_test_api_server"],
        cwd=API_DIR, env=child_environment(address, scratch_dir=str(tmp_path)),
        capture_output=True, text=True, timeout=60,
    )

    assert child.returncode != 0 and not child.stdout
    assert "only run against localhost" in child.stderr
    assert "SECRET" not in str(stopped.value) + child.stderr


def test_the_child_gets_no_setting_that_reaches_a_real_service(monkeypatch, tmp_path):
    for name in ("SUPABASE_SERVICE_ROLE_KEY", "RESEND_API_KEY", "PGHOSTADDR", "HTTPS_PROXY"):
        monkeypatch.setenv(name, "real")
    monkeypatch.setenv("SCORING_MODE", "queue")

    environment = child_environment("url", scratch_dir=str(tmp_path))

    assert "real" not in environment.values()
    assert environment["SCORING_MODE"] == "direct"
    assert (environment["TRACING"], environment["TRACE_FILE"]) == ("off", "")
    traced = child_environment("url", scratch_dir=str(tmp_path), trace_file="/t.jsonl")
    assert (traced["TRACING"], traced["TRACE_FILE"]) == ("file", "/t.jsonl")


def test_importing_the_harness_connects_to_nothing():
    """``app`` reads .env, which points at staging, as soon as it is imported."""
    code = (
        "import sys, scripts.load_test_api\n"
        "assert not [name for name in sys.modules if name.split('.')[0] == 'app']"
    )
    subprocess.run([sys.executable, "-c", code], cwd=API_DIR, check=True, timeout=60)


def test_send_times_are_fixed_in_advance():
    events = scenario.schedule(30, **SCHEDULE)

    assert events == scenario.schedule(30, **SCHEDULE)
    assert [event.at for event in events] == sorted(event.at for event in events)
    saves = [event.at for event in events if event.kind == "save"]
    assert saves == [index / 5 for index in range(75)]
    assert sum(event.kind == "history" for event in events) == 30
    finishes = [event for event in events if event.kind == "finish"]
    assert sorted(event.index for event in finishes) == list(range(30))
    assert all(3 <= event.at <= 5 for event in finishes)
    assert not [event for event in scenario.schedule(0, **SCHEDULE) if event.kind == "finish"]


def test_latency_counts_from_the_scheduled_time():
    async def reply(_request):
        await asyncio.sleep(0.05)
        return httpx.Response(200)

    async def send_late():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(reply), base_url="http://api"
        ) as http:
            client = scenario.Client(http)
            client.start -= 1.0  # one second into the run, so 0.5 is already past
            return await client.send("save", "/", "user", 0.5)

    sample = asyncio.run(send_late())

    assert sample.late >= 0.5 and sample.latency >= sample.late + 0.04
    assert sample.status == 200


def test_percentiles_leave_out_warmup_and_mark_a_late_client():
    samples = [scenario.Sample("save", 1.0, 9.0, 0.0, 200)]  # during warm-up
    samples += [scenario.Sample("save", 4.0, n / 1000, 0.0, 200) for n in range(1, 101)]
    samples += [scenario.Sample("report", 40.0, 2.0, 0.0, 502)]

    run = results.summarize_run(10, samples, [4.0, 5.0], PEAKS, warmup=3, window=12)
    level = results.summarize_level(10, [run])

    save = level["endpoints"]["save"]
    assert (save["samples"], save["p50_ms"], save["p95_ms"], save["p99_ms"]) == (100, 50, 95, 99)
    assert level["endpoints"]["report"]["errors"] == {"502": 1}
    assert run["valid"]

    behind = results.summarize_run(
        10, [scenario.Sample("save", 4.0, 1.0, 0.5, 200)], [], PEAKS, warmup=3, window=12
    )
    assert not behind["valid"]
    assert results.summarize_level(10, [behind])["endpoints"] == {}


def _level(level, p95, errors=None):
    spread = {"median": p95, "min": p95 - 1, "max": p95 + 1}
    save = {"ok_run_p95_ms": spread, "errors": errors or {}}
    return {"level": level, "endpoints": {"save": save}}


@pytest.mark.parametrize(
    "p95s, stalls_at, twice_idle_at",
    [
        ({0: 10, 10: 25, 20: 41, 40: 900}, 40, 10),  # noise over twice idle is no stall
        ({0: 200, 10: 300, 40: 301}, 40, None),  # 300 ms itself is not over
        ({0: 20, 10: 40}, None, None),
        ({10: 250, 20: 350}, 20, None),  # no idle level
    ],
)
def test_a_stall_and_twice_idle_are_found_separately(p95s, stalls_at, twice_idle_at):
    stall = results.find_stall([_level(level, p95) for level, p95 in p95s.items()])

    assert (stall["level"], stall["over_twice_idle_level"]) == (stalls_at, twice_idle_at)


def test_the_headline_does_not_call_twice_idle_a_stall():
    text = "\n".join(results._headlines(results.find_stall([_level(0, 10), _level(20, 50)])))

    assert "did not stall at any level tried" in text
    assert "level 20 first" in text and "10 (9-11) ms" in text
    assert "between two of them" in text


def _run(level, samples):
    return results.summarize_run(level, samples, [], PEAKS, warmup=3, window=12)


def test_failed_saves_are_not_fast_saves_and_leave_the_level_inconclusive():
    samples = [scenario.Sample("save", 4.0, 0.5, 0.0, 200)]
    samples += [scenario.Sample("save", 4.0, 0.001, 0.0, 500) for _ in range(99)]

    level = results.summarize_level(40, [_run(40, samples)])
    stall = results.find_stall([level])
    text = "\n".join(results._headlines(stall))

    assert level["endpoints"]["save"]["ok_run_p95_ms"]["median"] == 500
    assert stall["inconclusive"] == [40] and stall["level"] is None
    assert "Inconclusive" in text and "did not stall" not in text
    assert "level 40: 99 x 500" in text


def test_a_level_with_no_valid_run_is_never_reported_as_no_stall():
    late = _run(80, [scenario.Sample("save", 4.0, 1.0, 0.5, 200)])

    for levels in ([results.summarize_level(80, [late])], []):
        text = "\n".join(results._headlines(results.find_stall(levels)))

        assert "Inconclusive" in text and "did not stall" not in text


def test_reports_per_second_covers_the_whole_burst_with_its_failures():
    samples = [
        scenario.Sample("finish", 3.5, 0.5, 0.0, 200),
        scenario.Sample("report", 4.0, 1.0, 0.0, 200),
        scenario.Sample("finish", 4.0, 0.5, 0.0, 200),
        scenario.Sample("report", 4.5, 9.0, 0.0, 502),  # the last outcome, at 13.5 s
    ]

    run = results.summarize_run(2, samples, [1.5], PEAKS, warmup=3, window=12)
    level = results.summarize_level(2, [run])
    report = {
        "label": "x", "environment": {}, "settings": {}, "runs": [run], "levels": [level],
        "stall": results.find_stall([level]),
    }

    assert run["reports_per_second"] == 0.1 and level["failed_reports"] == 1
    assert "| 2 | 1/1 | 1 | 1 | 0.1 (0.1-0.1) |" in results.to_markdown(report)


def _send(transport):
    async def send():
        async with httpx.AsyncClient(transport=transport, base_url="http://api") as http:
            return await scenario.Client(http).send("save", "/", "user", 0.0, body={})

    return asyncio.run(send())


def _transport(backend):
    """A real HTTP connection pool on a network that exists only in memory."""
    transport = httpx.AsyncHTTPTransport()
    transport._pool = httpcore.AsyncConnectionPool(network_backend=backend)
    return transport


def test_lateness_is_measured_when_the_request_has_gone():
    class SlowToConnect(httpcore.AsyncMockBackend):
        async def connect_tcp(self, *args, **kwargs):
            await asyncio.sleep(0.2)
            return await super().connect_tcp(*args, **kwargs)

    reply = [b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"]

    sample = _send(_transport(SlowToConnect(reply)))

    assert sample.status == 200 and sample.late >= 0.2


@pytest.mark.parametrize(
    "error, failure, valid",
    [
        (httpx.ConnectError, scenario.LOCAL_FAILURE, False),
        (httpx.WriteError, scenario.LOCAL_FAILURE, False),
        (httpx.ReadTimeout, "timeout", True),
        (httpx.RemoteProtocolError, "no reply", True),
    ],
)
def test_the_clients_own_failures_make_a_run_invalid(error, failure, valid):
    def fail(_request):
        raise error("fake")

    sample = _send(httpx.MockTransport(fail))
    run = results.summarize_run(0, [sample], [], PEAKS, warmup=0, window=12)

    assert (sample.status, sample.failure, run["valid"]) == (0, failure, valid)
    assert run["errors"]["save"] == {failure: 1}


@pytest.mark.parametrize(
    "module, stop_at", [("load_test_api", "database_url"), ("load_test_api_server", "checked_url")]
)
def test_each_process_raises_its_open_file_limit(module, stop_at):
    code = f"""
import resource
hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
resource.setrlimit(resource.RLIMIT_NOFILE, (256, hard))
from tests.integration import local_db
def stop(*_):
    raise SystemExit(str(resource.getrlimit(resource.RLIMIT_NOFILE)[0]))
local_db.{stop_at} = stop
import sys
sys.argv = ["x"]
from scripts import {module}
{module}.main()
"""
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=API_DIR, capture_output=True, text=True, timeout=60
    )

    assert int(done.stderr.strip()) > 256, done.stderr


def test_the_parent_never_reads_the_env_file(tmp_path):
    """A PGHOSTADDR in .env would send the seeding connection somewhere else."""
    code = f"""
import contextlib, os, pathlib, dotenv
dotenv.load_dotenv = lambda *a, **k: os.environ.update(PGHOSTADDR="10.0.0.5")
from scripts import load_test_api as load_test
from tests.integration import local_db
local_db.connection_problem = lambda url: None
local_db.temporary_database = contextlib.contextmanager(lambda url: (yield url.set(database="x")))
local_db.migrate = lambda url: None
load_test.OUTPUT_DIR = pathlib.Path({str(tmp_path)!r})
def started(*_):
    raise SystemExit("PGHOSTADDR=" + os.getenv("PGHOSTADDR", "unset"))
load_test.ApiProcess = started
load_test.main([])
"""
    environment = {
        name: value for name, value in os.environ.items()
        if name not in ("DATABASE_URL", "PGHOSTADDR", "TEST_DATABASE_URL")
    }
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=API_DIR, env=environment,
        capture_output=True, text=True, timeout=60,
    )

    assert done.stderr.strip().endswith("PGHOSTADDR=unset"), done.stderr


def test_the_database_is_checked_again_right_before_seeding(monkeypatch, tmp_path):
    class Api:
        def __init__(self, *_args):
            pass

        def read(self):
            monkeypatch.setenv("PGHOSTADDR", "10.0.0.5")  # appears after the first checks
            return {"port": 1}

        def close(self):
            pass

    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    monkeypatch.setattr(dotenv, "load_dotenv", dotenv.load_dotenv)  # restored afterwards
    monkeypatch.setattr(local_db, "connection_problem", lambda _url: None)
    monkeypatch.setattr(local_db, "temporary_database", lambda url: contextlib.nullcontext(url))
    monkeypatch.setattr(local_db, "migrate", lambda _url: None)
    monkeypatch.setattr(load_test, "use_database", lambda _url: create_engine("sqlite://"))
    monkeypatch.setattr(load_test, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(load_test, "ApiProcess", Api)
    monkeypatch.setattr(scenario, "seed_students", lambda *_a, **_k: pytest.fail("connected"))

    with pytest.raises(SystemExit, match="only run against localhost"):
        load_test.main([])


def test_provider_modes():
    def plans(mode):
        fake = provider_module.FakeProvider(mode, seed=3)
        return [fake.plan("scoring") for _ in range(200)]

    normal, slow, limited = plans("normal"), plans("slow"), plans("rate-limited")

    assert normal == plans("normal")
    assert all(1.3 <= seconds <= 4.1 and not refused for seconds, refused in normal)
    assert [s for s, _ in slow] == pytest.approx([s * 2.5 for s, _ in normal])
    assert 30 < sum(refused for _, refused in limited) < 90
    with pytest.raises(ValueError):
        provider_module.FakeProvider("fast")


def test_a_refused_call_is_a_429_and_calls_in_flight_are_counted(monkeypatch):
    from app.core.schemas.report import NewSessionReport
    from app.core.schemas.session import NewSessionPlan

    monkeypatch.setattr(provider_module, "RATE_LIMITED_SHARE", 1.0)
    fake = provider_module.FakeProvider("rate-limited", time_scale=0)

    with pytest.raises(provider_module.APIError) as error:
        fake.generate_content(config=SimpleNamespace(response_schema=NewSessionReport))

    assert error.value.code == 429 and fake.most == 1
    assert provider_module.reply_for(NewSessionPlan)[0] == "planning"


@pytest.mark.parametrize("skills, score_all", [(["ownership", "specificity"], True), (None, False)])
def test_scoring_replies_pass_the_real_schema(skills, score_all):
    from typing import get_args

    from app.core.schemas.evaluation import new_evaluation_schema
    from app.core.schemas.session import Skill

    schema = new_evaluation_schema(skills or list(get_args(Skill)), score_all=score_all)

    task, reply = provider_module.reply_for(schema)

    assert task == "scoring" and isinstance(reply, schema)


def test_only_the_launcher_replaces_sign_in(monkeypatch):
    sources = [path.read_text() for path in (API_DIR / "app").rglob("*.py")]
    assert not any(re.search(r"dependency_overrides|load_test", source) for source in sources)

    monkeypatch.setattr(app, "dependency_overrides", {})
    client = TestClient(app)
    token = {"Authorization": f"Bearer {uuid.uuid4()}"}
    # Importing the launcher changed nothing.
    assert get_current_claims not in app.dependency_overrides

    replace_sign_in(app)

    assert app.dependency_overrides[get_current_claims](token["Authorization"])["sub"]


@pytest.fixture
def database(monkeypatch, tmp_path):
    # A file, so that requests running at once each get a connection of their own.
    engine = create_engine(
        f"sqlite:///{tmp_path / 'load.db'}", poolclass=NullPool,
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    with engine.begin() as connection:
        create_tables(connection)
        # The rest need only their column names.
        for name in ("app_users", "career_profiles", "resumes", "job_postings"):
            columns = ", ".join(column.name for column in Base.metadata.tables[name].columns)
            connection.execute(text(f"create table {name} ({columns})"))
    monkeypatch.setitem(SessionLocal.kw, "bind", engine)
    yield engine
    engine.dispose()


def test_the_scenario_works_against_the_real_app(database, monkeypatch, caplog):
    monkeypatch.setattr(app, "dependency_overrides", {})
    replace_sign_in(app)
    fake = provider_module.FakeProvider(time_scale=0)
    monkeypatch.setattr(gemini_client, "_client", fake)
    students = scenario.seed_students(database, finishers=2, savers=2)
    events = [
        scenario.Event(0.0, "save", 0),
        scenario.Event(0.0, "history", 0),
        scenario.Event(0.0, "finish", 0),
        scenario.Event(0.05, "finish", 1),
        scenario.Event(0.1, "save", 1),
    ]

    async def drive():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://api") as http:
            client = scenario.Client(http)
            return client.samples, await scenario.run_schedule(client, events, students)

    samples, waits = asyncio.run(drive())

    assert sorted((sample.endpoint, sample.status) for sample in samples) == [
        ("finish", 200), ("finish", 200), ("history", 200),
        ("report", 200), ("report", 200), ("save", 200), ("save", 200),
    ]
    assert len(waits) == 2

    client = TestClient(app)

    def get(path, user_id):
        return client.get(path, headers={"Authorization": f"Bearer {user_id}"}).json()

    for finisher in students.finishers:
        report = get(f"/api/reports/{finisher.session_id}", finisher.user_id)
        assert report["unscored_turns"] == []
        # The fake's quotes survive the real quote check.
        assert report["report"]["strengths"][0]["quote"] == provider_module.QUOTE
        last = get(f"/api/sessions/{finisher.session_id}", finisher.user_id)["turns"][-1]
        assert last["evaluation_status"] == "scored"
        assert last["evaluation"]["dimensions"][0]["quote"] == provider_module.QUOTE
    for saver in students.savers:
        turns = get(f"/api/sessions/{saver.session_id}", saver.user_id)["turns"]
        assert len(turns) == scenario.ANSWERS_BEFORE_SAVE + 1
        assert turns[-1]["answer_text"] == provider_module.ANSWER.strip()
    history = get("/api/sessions/", students.browsers[0])
    assert len(history["sessions"]) == scenario.PAST_INTERVIEWS
    assert "quotes_removed" not in caplog.text


def test_each_student_sends_through_their_own_client():
    """One pool for everyone made the client late at 80 students."""
    used = []

    def client_named(name):
        def reply(_request):
            used.append(name)
            return httpx.Response(200, json={})

        return httpx.AsyncClient(transport=httpx.MockTransport(reply), base_url="http://api")

    async def run():
        client = scenario.Client(
            client_named("shared"), {"a": client_named("a"), "b": client_named("b")}
        )
        for user_id in ("a", "b", "someone else"):
            await client.send("save", "/", user_id, 0.0, body={})

    asyncio.run(run())

    assert used == ["a", "b", "shared"]


def test_every_student_gets_a_connected_client(monkeypatch):
    connected = []

    def http_client(_base_url):
        def reply(request):
            connected.append(request.url.path)
            return httpx.Response(404)

        return httpx.AsyncClient(transport=httpx.MockTransport(reply), base_url="http://api")

    monkeypatch.setattr(scenario, "http_client", http_client)
    interview = scenario.Interview
    students = scenario.Students([interview("a", "s1")], [interview("b", "s2")], ["c"])

    async def run():
        async with contextlib.AsyncExitStack() as cleanup:
            browsers = await scenario.open_browsers("http://api", students, cleanup)
            assert not any(browser.is_closed for browser in browsers.values())
        return browsers

    browsers = asyncio.run(run())

    assert set(browsers) == {"a", "b", "c"}
    assert len(connected) == 3
    assert all(browser.is_closed for browser in browsers.values())
