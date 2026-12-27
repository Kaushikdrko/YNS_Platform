"""The staging load client: what it refuses, and a run against a local API and worker."""

import asyncio
import base64
import json
from collections import deque
from contextlib import nullcontext

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.assistants.planner import plan_session
from app.core.assistants.reporter import generate_report
from app.core.schemas.student import PassionProfile, StudentProfile
from app.models import InterviewTurn
from app.services import gemini_client
from app.services.fake_gemini import FakeGemini
from scripts import load_test_api_queue as queue_mode
from scripts import load_test_api_scenario as scenario
from scripts import staging_database, staging_load, staging_seed
from tests.unit.test_staging_seed import PASSWORD, Accounts

STAGING = staging_load.STAGING_URL
NAMED = ["--url", STAGING, "--label", "x", "--gemini", "simulated"]


def _token(project):
    claims = {"aud": project, "iss": f"https://securetoken.google.com/{project}"}
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{body}.signature"


def test_only_staging_and_a_local_api_are_accepted():
    assert staging_load.is_local(STAGING) is False
    assert staging_load.is_local(STAGING + "/") is False
    assert staging_load.is_local("http://127.0.0.1:8123") is True
    for url in (
        "https://yns-api-123.us-central1.run.app",
        STAGING.replace("https", "http"),
        STAGING + ".example.com",
        "http://127.0.0.1@example.com",
        "http://10.0.0.5:8000",
        "https://localhost:8000",
    ):
        with pytest.raises(staging_load.LoadError):
            staging_load.is_local(url)


def test_real_gemini_is_only_for_a_smoke_test():
    real = ["--url", STAGING, "--label", "x", "--gemini", "real"]
    assert staging_load.parse_options([*real, "--finish", "5"]).finish == 5
    for arguments in (
        [*real, "--finish", "6"],
        [*real, "--finish-rate", "0.1"],
        [*real, "--create-rate", "1"],
        ["--url", STAGING, "--label", "x"],
        [*NAMED, "--duration", "3000"],
        [*NAMED, "--save-rate", "-1"],
        ["--url", STAGING, "--label", "../x", "--gemini", "simulated"],
    ):
        with pytest.raises(SystemExit):
            staging_load.parse_options(arguments)


def test_the_schedule_has_bursts_steady_finishes_and_new_interviews():
    options = staging_load.parse_options([
        *NAMED, "--finish", "4", "--finish-rate", "0.5", "--warmup", "10", "--duration", "20",
        "--spread", "2", "--create-rate", "1",
    ])

    events = staging_load.schedule(options)

    finishes = [event for event in events if event.kind == "finish"]
    assert sorted(event.index for event in finishes) == list(range(14))
    assert sum(10 <= event.at <= 12 for event in finishes) >= 4
    assert sum(event.kind == "create" for event in events) == 30
    assert [event.at for event in events] == sorted(event.at for event in events)


def test_a_cold_start_has_no_warm_up():
    options = staging_load.parse_options([*NAMED, "--cold", "--finish", "5"])
    assert options.warmup == 0


def test_sign_in_gets_a_staging_token_and_keeps_secrets_out_of_errors():
    students = [{"id": "u1", "email": "yns-load-001@example.com"}]
    seen = []

    def firebase(request):
        seen.append(request)
        if json.loads(request.content)["password"] != PASSWORD:
            return httpx.Response(400, json={"error": {"message": "INVALID_LOGIN_CREDENTIALS"}})
        return httpx.Response(200, json={"idToken": _token("yns-interview-staging")})

    async def sign_in(password):
        async with httpx.AsyncClient(transport=httpx.MockTransport(firebase)) as http:
            return await staging_load.sign_in(http, students, "api-key", password)

    assert asyncio.run(sign_in(PASSWORD)) == {"u1": _token("yns-interview-staging")}
    assert "api-key" not in str(seen[0].url) and seen[0].headers["x-goog-api-key"] == "api-key"
    with pytest.raises(staging_load.LoadError) as refused:
        asyncio.run(sign_in("wrong-password"))
    assert "INVALID_LOGIN_CREDENTIALS" in str(refused.value)
    assert "wrong-password" not in str(refused.value) and "api-key" not in str(refused.value)


@pytest.mark.parametrize("failures, signed_in", [(2, True), (99, False)])
def test_sign_in_is_tried_again_after_an_outage(monkeypatch, failures, signed_in):
    monkeypatch.setattr(staging_load, "SECONDS_BETWEEN_SIGN_INS", (0, 0, 0, 0))
    requests = []

    def firebase(request):
        requests.append(request)
        if len(requests) > failures:
            return httpx.Response(200, json={"idToken": _token("yns-interview-staging")})
        if len(requests) == 1:
            raise httpx.ConnectError("down")
        return httpx.Response(503, json={"error": {"message": "unavailable"}})

    async def sign_in():
        async with httpx.AsyncClient(transport=httpx.MockTransport(firebase)) as http:
            return await staging_load.sign_in(http, [{"id": "u1", "email": "a@example.com"}], "key", PASSWORD)

    if signed_in:
        assert asyncio.run(sign_in()) == {"u1": _token("yns-interview-staging")}
    else:
        with pytest.raises(staging_load.LoadError, match="503"):
            asyncio.run(sign_in())
        assert len(requests) == 5


@pytest.mark.parametrize("token", ["", "a.b.c", _token("another-project")])
def test_a_token_for_another_project_is_refused(token):
    with pytest.raises(staging_load.LoadError):
        staging_load.check_token(token)


def test_a_draft_is_reused_and_each_interview_used_once(tmp_path):
    manifest = {"finish": [["u1", "f1"], ["u2", "f2"]], "save": [["u1", "s1"]]}
    used = tmp_path / "seed.used"
    supply = staging_load.Supply(manifest, used)

    supply.to_finish(1)
    draft = supply.draft()
    assert supply.draft() is None
    supply.idle.append(draft._replace(version=1))
    assert supply.draft().version == 1

    again = staging_load.Supply(manifest, used)
    assert again.finish == deque([["u2", "f2"]]) and not again.save


def test_errors_keep_their_code_and_the_window_leaves_out_the_warm_up():
    def outcome(endpoint, at, status, error="", latency=0.1):
        sample = scenario.Sample(endpoint, at, latency, 0.0, status)
        return staging_load.Outcome(sample, error)

    busy = httpx.Response(503, json={"code": "ai_busy"})
    limit = httpx.Response(429, json={"detail": {"code": "daily_limit_reached"}})
    refused = scenario.Sample("create", 12, 0.02, 0.0, 503)
    assert staging_load._error(refused, busy) == "503 ai_busy"
    assert staging_load._error(refused._replace(status=429), limit) == "429 daily_limit_reached"
    assert staging_load._error(refused._replace(status=429), httpx.Response(429, text="Rate exceeded")) == "429"

    result = staging_load.summarize(
        [
            outcome("save", 5, 200, latency=9),
            outcome("save", 15, 200, latency=0.2),
            outcome("create", 12, 503, "503 ai_busy", latency=0.02),
        ],
        [(10.0, 40.0, 40.0), (11.0, None, 70.0)], warmup=10, duration=20, burst=True,
    )

    assert result["endpoints"]["save"]["requests"] == 1
    assert result["endpoints"]["save"]["ok_ms"]["p95"] == 200
    assert result["endpoints"]["create"]["refused_ms"]["p50"] == 20
    assert (result["finishes"], result["reports_ready"], result["reports_per_minute"]) == (2, 1, 1.0)
    assert not result["invalid_reason"]


def test_a_run_against_a_local_api_and_worker(database, empty_database, tmp_path):
    """Queue mode, as on staging, with the load test's fake provider and replaced sign-in."""
    manifest = tmp_path / "seed.json"
    options = staging_seed.Options(students=12, finish=2, save=2, unscored=2)
    seeding = create_engine(empty_database, poolclass=NullPool)
    staging_seed.seed(
        seeding, Accounts(), options, apply=True, password=PASSWORD, manifest=manifest,
        say=lambda _line: None,
    )
    stack = queue_mode.Stack(
        empty_database, "normal", 1, trace_file=None, duplicate_share=0, drop_share=0
    )
    try:
        url = f"http://127.0.0.1:{stack.read()['port']}"
        staging_load.main([
            "--url", url, "--label", "local", "--manifest", str(manifest), "--out", str(tmp_path),
            "--finish", "4", "--spread", "1", "--finish-rate", "0.5", "--warmup", "1",
            "--duration", "4", "--save-rate", "3", "--history-rate", "2", "--create-rate", "0.5",
        ])
    finally:
        stack.close()
        seeding.dispose()

    result = json.loads((tmp_path / "local.json").read_text())["result"]
    assert result["finishes"] == 6 and result["reports_ready"] == 6
    errors = {name: stats["errors"] for name, stats in result["endpoints"].items() if stats["errors"]}
    assert not errors
    assert {"finish", "save", "history", "create", "status"} <= set(result["endpoints"])
    assert len(staging_seed.used_file(manifest).read_text().split()) >= 7
    drafts = [session_id for _, session_id in json.loads(manifest.read_text())["save"]]
    with Session(seeding) as db:
        versions = list(db.scalars(
            select(InterviewTurn.answer_version)
            .where(InterviewTurn.turn_index == scenario.ANSWERS_BEFORE_SAVE)
            .where(InterviewTurn.session_id.in_(drafts))
        ))
    # 3 a second for 5 seconds, each stored once, and a draft saved again moves on.
    assert sum(versions) == 15 and max(versions) > 1
    markdown = (tmp_path / "local.md").read_text()
    assert "Not measured by the client" in markdown and "## Database" not in markdown


def test_steady_throughput_is_what_the_window_saw():
    reports = [(10.0, 20.0, 20.0), (15.0, 29.0, 29.0), (25.0, 90.0, 90.0), (26.0, None, 300.0)]

    result = staging_load.summarize([], reports, warmup=10, duration=20, burst=False)

    assert result["reports_per_minute"] == 6.0
    assert "window" in result["throughput_clock"]


def test_cold_is_only_for_a_few_finishes():
    for arguments in (["--finish", "6"], ["--finish-rate", "0.1"], ["--create-rate", "1"]):
        with pytest.raises(SystemExit):
            staging_load.parse_options([*NAMED, "--cold", *arguments])


@pytest.mark.parametrize("read, counted", [(200, True), (500, False)])
def test_a_report_is_ready_only_once_it_is_read(read, counted):
    calls = []

    def api(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/status"):
            return httpx.Response(200, json={"status": "ready"})
        if request.url.path.startswith("/api/reports/"):
            # Not written at the first look, and then read or not.
            return httpx.Response(404 if calls.count(request.url.path) == 1 else read)
        return httpx.Response(200)

    async def wait():
        async with httpx.AsyncClient(transport=httpx.MockTransport(api), base_url="http://api") as http:
            client = scenario.Client(http)
            ready = await scenario.poll_for_report(client, scenario.Interview("u", "s"))
            return ready, client.samples

    ready, samples = asyncio.run(wait())

    report = next(sample for sample in samples if sample.endpoint == "report read")
    assert ready == (report.scheduled + report.latency if counted else None)


def _simulated(monkeypatch):
    """A plan and a report as staging's worker would write them with FAKE_GEMINI."""
    monkeypatch.setenv("FAKE_GEMINI", "true")
    monkeypatch.setattr(gemini_client, "_client", FakeGemini(time_scale=0))
    profile = StudentProfile(
        student_id="s", career_stage="college_student", target_role="Engineer",
        passion_profile=PassionProfile(problem_to_solve="New students have nowhere to study."),
    )
    plan = plan_session(profile, "behavioral").model_dump(mode="json")
    turns = [{
        "question": plan["questions"][0], "answer_text": scenario.ANSWER,
        "evaluation": scenario.EVALUATION, "follow_up": None, "turn_index": 0,
    }]
    report = generate_report({"session_plan": plan}, turns, profile).model_dump(mode="json")
    return plan, report


def _staging(monkeypatch, tmp_path, plan, report):
    """Staging's API as a function. Returns the requests it got and the run's arguments."""
    requests = []

    def api(request):
        path, method = request.url.path, request.method
        requests.append(f"{method} {path}")
        if (method, path) == ("POST", "/api/sessions/"):
            return httpx.Response(200, json={"session_id": "new", "session_plan": plan})
        if path.endswith("/status"):
            return httpx.Response(200, json={"status": "ready"})
        if path.startswith("/api/reports/"):
            return httpx.Response(200, json={"report": report, "unscored_turns": []})
        return httpx.Response(200, json={})

    async def signed_in(_http, students, _key, _password):
        return {student["id"]: f"token-{student['id']}" for student in students}

    monkeypatch.setattr(staging_load, "sign_in", signed_in)
    monkeypatch.setattr(
        staging_load, "_new_http",
        lambda url, _context: httpx.AsyncClient(transport=httpx.MockTransport(api), base_url=url),
    )
    monkeypatch.setenv("NEXT_PUBLIC_FIREBASE_API_KEY", "key")
    monkeypatch.setenv("LOAD_TEST_PASSWORD", PASSWORD)
    counts = staging_database.Counts(api=2, worker=3, everyone=6, reports_waiting=0)
    monkeypatch.setattr(staging_database, "connect_to_staging", lambda: nullcontext("connection"))
    monkeypatch.setattr(staging_database, "count", lambda _connection: counts)
    monkeypatch.setattr(staging_database, "unfinished", lambda _connection: 0)
    monkeypatch.setattr(
        staging_database, "close_app_connections",
        lambda _connection: requests.append("connections closed"),
    )
    manifest = tmp_path / "seed.json"
    manifest.write_text(json.dumps({
        "students": [{"id": "u1", "email": "a@example.com"}, {"id": "u2", "email": "b@example.com"}],
        "browsers": ["u2"], "unscored": 1, "finish": [["u1", "f1"], ["u1", "f2"]], "save": [],
    }))
    arguments = [
        *NAMED, "--manifest", str(manifest), "--out", str(tmp_path), "--finish", "1",
        "--spread", "0", "--warmup", "0", "--duration", "1", "--save-rate", "0", "--history-rate", "0",
    ]
    return requests, arguments


def test_the_load_starts_only_after_both_replies_are_simulated(monkeypatch, tmp_path):
    requests, arguments = _staging(monkeypatch, tmp_path, *_simulated(monkeypatch))

    staging_load.main(arguments)

    saved = json.loads((tmp_path / "x.json").read_text())
    assert saved["settings"]["fake Gemini check"].startswith("passed")
    # The check used one interview and the run the other, and only the run's is counted.
    assert "POST /api/sessions/f1/finish" in requests and "POST /api/sessions/f2/finish" in requests
    # Closed after the check and before the load, so the run starts from none.
    closed = requests.index("connections closed")
    assert requests.index("POST /api/sessions/f1/finish") < closed < requests.index("POST /api/sessions/f2/finish")
    assert saved["database"]["most_connections"] == {"api": 2, "worker": 3, "everyone": 6}
    assert "Most connections, each at its own moment: 2 API, 3 worker, 6 in all" in (tmp_path / "x.md").read_text()
    assert "create" not in saved["result"]["endpoints"]
    assert saved["result"]["endpoints"]["finish"]["requests"] == 1


@pytest.mark.parametrize("real", ["plan", "report"])
def test_a_reply_that_may_be_real_stops_the_run(monkeypatch, tmp_path, real):
    plan, report = _simulated(monkeypatch)
    if real == "plan":
        plan["questions"][0]["text"] = "Tell me about a project you are proud of."
    else:
        report["recommended_next_steps"] = ["Practice telling one story with a clear result."]
    requests, arguments = _staging(monkeypatch, tmp_path, plan, report)

    with pytest.raises(SystemExit, match="simulated"):
        staging_load.main(arguments)

    assert "POST /api/sessions/f2/finish" not in requests and not (tmp_path / "x.json").exists()
    if real == "plan":
        assert requests == ["POST /api/sessions/"]


def test_a_cold_run_says_it_was_not_checked(monkeypatch, tmp_path):
    requests, arguments = _staging(monkeypatch, tmp_path, {}, {})

    staging_load.main([*arguments, "--cold"])

    saved = json.loads((tmp_path / "x.json").read_text())
    assert saved["settings"]["fake Gemini check"].startswith("NOT checked")
    assert "POST /api/sessions/" not in requests and "connections closed" not in requests


@pytest.mark.parametrize("cold", [True, False])
@pytest.mark.parametrize("gone", [True, False])
def test_a_start_from_zero_is_checked_before_the_wait(monkeypatch, tmp_path, cold, gone):
    requests, arguments = _staging(monkeypatch, tmp_path, *_simulated(monkeypatch))

    async def wait(_connection, at_least, at_most, *, api_too):
        assert (at_least, at_most, api_too) == (960, 1560, cold)
        requests.append("idle")
        return staging_database.Idled(970.0, 0, 0 if gone else 1, gone)

    monkeypatch.setattr(staging_database, "wait_until_idle", wait)

    staging_load.main([*arguments, "--idle", "960", *(["--cold"] if cold else [])])

    saved = json.loads((tmp_path / "x.json").read_text())
    assert saved["settings"]["fake Gemini check"].startswith("passed")
    assert saved["settings"]["waited without traffic"].startswith("970 s")
    assert ("start from zero" in saved["result"]["invalid_reason"]) is not gone
    idle = requests.index("idle")
    assert requests.index("POST /api/sessions/f1/finish") < idle < requests.index("POST /api/sessions/f2/finish")
    # A cold run's first request is the student's. Otherwise the API is connected to first.
    opened = "GET /load-test-open-connection"
    if cold:
        assert requests[idle + 1] == "POST /api/sessions/f2/finish" and opened not in requests
    else:
        assert opened in requests[idle:] and opened not in requests[:idle]


@pytest.mark.parametrize("option", [True, False])
def test_a_missing_report_can_make_a_run_not_count(monkeypatch, tmp_path, option):
    _requests, arguments = _staging(monkeypatch, tmp_path, {}, {})

    async def never(_client, _interview):
        return None

    monkeypatch.setattr(scenario, "poll_for_report", never)

    staging_load.main([*arguments, "--cold", *(["--all-reports"] if option else [])])

    reason = json.loads((tmp_path / "x.json").read_text())["result"]["invalid_reason"]
    assert reason == ("only 0 of 1 reports were read" if option else "")


def test_the_wait_must_leave_time_for_the_run_before_sign_in_expires():
    assert staging_load.parse_options([*NAMED, "--idle", "960", "--finish", "90"]).idle == 960
    for arguments in ([*NAMED, "--idle", "960", "--duration", "900"],
                      ["--url", "http://127.0.0.1:1", "--label", "x", "--idle", "1"]):
        with pytest.raises(SystemExit):
            staging_load.parse_options(arguments)


def test_connections_open_a_few_at_a_time():
    now = most = answered = 0

    async def answer(_request):
        nonlocal now, most, answered
        now += 1
        most = max(most, now)
        await asyncio.sleep(0.001)
        now -= 1
        answered += 1
        return httpx.Response(404)

    async def open_all():
        clients = [
            httpx.AsyncClient(base_url="http://test", transport=httpx.MockTransport(answer)) for _ in range(30)
        ]
        await staging_load.open_connections(clients)

    asyncio.run(open_all())
    assert (answered, most) == (30, staging_load.CONNECTIONS_AT_ONCE)
