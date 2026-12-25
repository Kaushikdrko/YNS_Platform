"""The local demo's own parts: demo/ and docker-compose.demo.yml."""

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app.core.assistants.quotes import checked_quote
from app.models import InterviewSession, InterviewTurn, SessionReport
from app.services import fake_gemini, gemini_client
from demo import queue as demo_queue
from demo import record, seed, traces

API_DIR = Path(__file__).resolve().parents[2]
ROOT = API_DIR.parent
COMPOSE = yaml.safe_load((ROOT / "docker-compose.demo.yml").read_text())
SERVICES = COMPOSE["services"]
DOCKERFILES = [API_DIR / "demo" / "Dockerfile", API_DIR / "demo" / "auth" / "Dockerfile"]


def test_every_port_is_on_this_machine_only():
    ports = [port for service in SERVICES.values() for port in service.get("ports", [])]
    assert len(ports) == 3
    assert all(port.startswith("127.0.0.1:") for port in ports)


def test_every_image_and_package_is_pinned():
    pulled = [service["image"] for service in SERVICES.values() if "build" not in service]
    pulled += [
        line.split()[1] for path in DOCKERFILES for line in path.read_text().splitlines()
        if line.startswith("FROM ")
    ]
    pulled += SERVICES["demo-web"]["build"]["additional_contexts"].values()
    assert len(pulled) == 5
    assert all(re.search(r":\d+\.\d+[^@]*@sha256:[0-9a-f]{64}$", image) for image in pulled)

    package = json.loads((API_DIR / "demo" / "auth" / "package.json").read_text())
    assert all(re.fullmatch(r"\d+\.\d+\.\d+", version) for version in package["dependencies"].values())


def test_the_web_image_overrides_the_base_that_its_dockerfile_names():
    name, = SERVICES["demo-web"]["build"]["additional_contexts"]
    assert f"FROM {name} AS base" in (ROOT / "yns-web" / "Dockerfile").read_text()


def test_the_constraints_match_the_requirements():
    """After changing requirements.txt, run the command in the demo's build notes."""
    constraints = (API_DIR / "demo" / "constraints.txt").read_text().splitlines()
    for line in (API_DIR / "requirements.txt").read_text().splitlines():
        assert re.sub(r"\[.*?\]", "", line) in constraints


def test_nothing_is_read_from_an_env_file():
    assert "${" not in (ROOT / "docker-compose.demo.yml").read_text()
    assert not any("env_file" in service for service in SERVICES.values())


def test_nothing_starts_before_what_it_needs_is_healthy():
    needs = {name: service.get("depends_on", {}) for name, service in SERVICES.items()}
    assert needs["demo-api"].keys() == {"demo-seed", "demo-queue", "demo-worker"}
    for waiting in needs.values():
        for name, how in waiting.items():
            once = name == "demo-seed"
            assert how["condition"] == ("service_completed_successfully" if once else "service_healthy")
            assert once or "healthcheck" in SERVICES[name]


def test_the_check_comes_before_the_migrations():
    # One command, whose first import runs the check. A shell could run Alembic first.
    assert SERVICES["demo-seed"]["command"] == ["python", "-m", "demo.seed"]
    assert not any("MIGRATION_DATABASE_URL" in service.get("environment", {}) for service in SERVICES.values())


def test_migrations_only_use_the_checked_database(empty_database, monkeypatch):
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "postgresql+psycopg2://x:x@127.0.0.1:1/staging")
    seed.migrate(empty_database.render_as_string(hide_password=False))
    engine = create_engine(empty_database)
    assert "report_jobs" in inspect(engine).get_table_names()
    engine.dispose()


def run_in_the_demo(code):
    environment = {
        key: str(value) for key, value in SERVICES["demo-api"]["environment"].items() if key != "TRACING"
    }
    code = "import dotenv; dotenv.load_dotenv = lambda *a, **k: False\n" + code
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=API_DIR, capture_output=True, text=True,
        env={"PATH": os.environ["PATH"], **environment},
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


def test_cloud_features_answer_with_a_short_message():
    """In a process of its own, because demo.api changes the app it imports."""
    found = run_in_the_demo("""
import json
from fastapi.testclient import TestClient
from app.dependencies import get_current_student, is_champion
from demo.api import app

client = TestClient(app)
paths = ["/api/sessions/s/transcriptions", "/api/job-postings/import"]
signed_out = [client.post(path).status_code for path in paths]
app.dependency_overrides[get_current_student] = lambda: "student"
replies = [client.post(path) for path in paths]
print(json.dumps({
    "signed_out": signed_out,
    "status": [reply.status_code for reply in replies],
    "messages": [reply.json()["detail"] for reply in replies],
    "sign_up": client.post("/api/auth/otp/start", json={"email": "a@example.com"}).json(),
    "champion": is_champion({"email": "champion@example.com", "email_verified": True}),
    "unverified": is_champion({"email": "champion@example.com", "email_verified": False}),
}))
""")
    assert found["signed_out"] == [401, 401]
    assert found["status"] == [400, 400]
    assert all("turned off in the demo" in message for message in found["messages"])
    assert found["sign_up"]["success"] is False and "README" in found["sign_up"]["error"]
    assert found["champion"] and not found["unverified"]


def test_the_app_sends_its_tasks_to_the_stand_in():
    found = run_in_the_demo("""
import json, httpx
from demo.setup import send_tasks_to_the_stand_in
from app.services import scoring_queue

sent = []
def post(url, **options):
    sent.append([url, options["json"]])
    return httpx.Response(200)
httpx.post = post
send_tasks_to_the_stand_in()
scoring_queue.add_report_task("some-session")
print(json.dumps(sent))
""")
    [[url, task]] = found
    assert url == "http://demo-queue:8080/tasks"
    assert task["httpRequest"]["url"] == "http://demo-worker:8080/tasks/write-report"


def test_the_stand_in_queues_what_it_is_sent(monkeypatch):
    added = []
    monkeypatch.setattr(demo_queue.TaskQueue, "add", lambda _self, task: added.append(task))
    with TestClient(demo_queue.app) as client:
        assert client.post("/tasks", json={"httpRequest": {}}).status_code == 200
        assert client.get("/health").json()["abandoned"] == 0
    assert added == [{"httpRequest": {}}]


def test_the_seeded_history_is_complete_and_added_once(database, monkeypatch, tmp_path):
    monkeypatch.setattr(seed, "RECORDING", tmp_path / "none.json")
    monkeypatch.setattr(fake_gemini, "allows_fake_ai", lambda _demo: True)
    monkeypatch.setattr(gemini_client, "_client", fake_gemini.FakeGemini(time_scale=0))
    now = datetime.now(timezone.utc)
    with Session(database) as db, db.begin():
        assert seed.seed_history(db, now)
    with Session(database) as db, db.begin():
        assert not seed.seed_history(db, now)

    with Session(database) as db:
        sessions = db.scalars(select(InterviewSession).order_by(InterviewSession.started_at)).all()
        reports = [db.get(SessionReport, session.id) for session in sessions]
        assert len(sessions) == 3 and all(session.completed_at < now for session in sessions)
        scores = [report.overall for report in reports]
        assert scores == sorted(scores) and scores[0] < scores[-1]
        for turn in db.scalars(select(InterviewTurn)):
            assert turn.evaluation_status == ("scored" if turn.answer_text else "not_needed")
            texts = [turn.answer_text, *(item.reply_text for item in turn.follow_ups)]
            for item in (turn.evaluation or {"dimensions": []})["dimensions"]:
                assert checked_quote(item["quote"], *texts)


def test_recorded_feedback_is_saved_as_it_was_recorded(database, monkeypatch, tmp_path):
    monkeypatch.setattr(fake_gemini, "allows_fake_ai", lambda _demo: True)
    monkeypatch.setattr(gemini_client, "_client", fake_gemini.FakeGemini(time_scale=0))
    saved = {**record.record(), "model": "the-real-model"}
    monkeypatch.setattr(seed, "RECORDING", tmp_path / "recorded.json")
    seed.RECORDING.write_text(json.dumps(saved))
    with Session(database) as db, db.begin():
        assert seed.seed_history(db, datetime.now(timezone.utc))

    with Session(database) as db:
        assert len(db.scalars(select(InterviewSession)).all()) == 4
        assert db.get(SessionReport, seed.RECORDED_SESSION_ID).strengths == saved["report"]["strengths"]
        turns = db.scalars(
            select(InterviewTurn).where(InterviewTurn.session_id == seed.RECORDED_SESSION_ID)
            .order_by(InterviewTurn.turn_index)
        ).all()
        assert [turn.evaluation for turn in turns] == [turn["evaluation"] for turn in saved["turns"]]
        assert {turn.evaluation_source["model"] for turn in turns} == {"the-real-model"}
        assert [len(turn.follow_ups) for turn in turns] == [0, 1, 0, 0, 0]


def test_the_web_app_knows_which_interview_is_recorded():
    assert f"'{seed.RECORDED_SESSION_ID}'" in (ROOT / "yns-web" / "lib" / "demo.ts").read_text()


def span(name, number, parent=None, *, service="yns-api", trace="a", start=0, **attributes):
    return {
        "trace_id": trace, "span_id": str(number), "parent_span_id": parent and str(parent),
        "service": service, "name": name, "start_ns": start * 1_000_000, "duration_ms": 5.0,
        "attributes": attributes,
    }


def test_the_trace_viewer_joins_the_api_and_the_worker(tmp_path):
    api = [span("POST /finish", 1, **{"http.status_code": 200}),
           span("SELECT", 2, 1, start=1, **{"db.system": "postgresql", "yns.db.table": "report_jobs"}),
           span("GET /api/health", 9, trace="b")]
    worker = [span("POST /tasks/score", 3, 1, service="yns-worker", start=20),
              span("gemini.attempt", 4, 3, service="yns-worker", start=30, **{"yns.ai.task": "evaluate_answer"})]
    (tmp_path / "api.jsonl").write_text("".join(json.dumps(item) + "\n" for item in api) + '{"half')
    (tmp_path / "worker.jsonl").write_text("".join(json.dumps(item) + "\n" for item in worker))

    spans = traces.read_spans(tmp_path)
    tree, = traces.trees(spans)
    lines = tree.splitlines()
    assert [line.split("] ")[1].split("  ")[0] for line in lines[1:]] == [
        "POST /finish", "POST /tasks/score", "gemini.attempt"]
    assert "1 database steps" in lines[1] and "evaluate_answer" in lines[3]
    assert "report_jobs" in next(traces.trees(spans, database=True))
    assert list(traces.trees(spans, route="nothing")) == []


@pytest.mark.parametrize("module", ["demo.seed", "demo.check"])
def test_the_demo_scripts_are_refused_outside_demo_mode(module):
    done = subprocess.run(
        [sys.executable, "-c",
         "import dotenv, runpy; dotenv.load_dotenv = lambda *a, **k: False; "
         f"runpy.run_module('{module}', run_name='__main__')"],
        cwd=API_DIR, capture_output=True, text=True,
        env={"PATH": os.environ["PATH"], "DATABASE_URL": "postgresql+psycopg2://x:x@127.0.0.1:1/x"},
    )
    assert done.returncode != 0 and "DEMO_MODE" in done.stderr
