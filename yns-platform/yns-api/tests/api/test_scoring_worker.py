"""Scoring through the queue: the API, the worker and the saved answer together.

The real queries run on SQLite with a fake Gemini client. SQLite has no row locks,
so simultaneous deliveries are in tests/integration/test_reliable_sessions.py.
"""

import json
import logging
import uuid
from collections import deque
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.genai.errors import APIError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import NullPool

from app import worker
from app.api.reports import service as reports
from app.api.sessions import scoring
from app.core.schemas.evaluation import TurnEvaluation
from app.core.schemas.student import StudentProfile
from app.database import SessionLocal
from app.dependencies import get_current_student
from app.log_config import JsonFormatter
from app.main import app
from app.models import InterviewSession, SessionReport
from app.services import gemini_client, scoring_queue
from app.services.session_store import get_turn

STUDENT = str(uuid.uuid4())
REAL_ADD_TASK = scoring_queue.add_task
MARKER = "SYNTHETIC-STUDENT-MARKER-7f3a"
QUESTIONS = [
    {
        "id": f"q{number}",
        "category": "values",
        "difficulty": "core",
        "text": f"Question {number}?",
        "intent": "Purpose",
        "rubric_focus": ["specificity"],
    }
    for number in range(3)
]


@pytest.fixture
def database(monkeypatch, tmp_path):
    # A file and separate connections, so unsaved changes are invisible to others.
    engine = create_engine(f"sqlite:///{tmp_path}/test.db", poolclass=NullPool)
    with engine.begin() as connection:
        # Without the Postgres types and defaults, which SQLite cannot read.
        connection.execute(text(
            "create table interview_sessions (id text primary key, user_id text, session_type text,"
            " status text, session_plan json, started_at timestamp, completed_at timestamp,"
            " created_at timestamp, creation_key text)"
        ))
        connection.execute(text(
            "create table interview_turns (id text primary key, session_id text, turn_index int,"
            " question json, answer_text text, evaluation json, created_at timestamp,"
            " answer_version int default 1, evaluation_status text default 'pending',"
            " evaluation_source json)"
        ))
        connection.execute(text(
            "create table session_reports (session_id text primary key, overall int,"
            " category_breakdown json, strengths json, growth_areas json,"
            " recommended_next_steps json, generated_at timestamp, unscored_turns json)"
        ))
    monkeypatch.setitem(SessionLocal.kw, "bind", engine)
    yield engine
    engine.dispose()


@pytest.fixture
def ai(monkeypatch):
    """A fake Gemini client. ``errors`` are raised first, one for each attempt."""
    fake = SimpleNamespace(calls=0, errors=deque(), parsed=True)

    def generate_content(**_kwargs):
        fake.calls += 1
        if fake.errors:
            raise fake.errors.popleft()
        evaluation = TurnEvaluation(
            dimensions=[{"name": "specificity", "score": 3, "rationale": "r", "quote": None}],
            overall=3, notable_strengths=["a"], notable_gaps=["b"],
        )
        return SimpleNamespace(parsed=evaluation if fake.parsed else None, usage_metadata=None)

    fake.models = SimpleNamespace(generate_content=generate_content)
    monkeypatch.setattr(gemini_client, "get_genai_client", lambda: fake)
    monkeypatch.setattr(gemini_client, "FIRST_RETRY_DELAY", 0)
    profile = StudentProfile.model_construct(
        career_stage="college_student", target_role=None, goals=[], interests=[]
    )
    monkeypatch.setattr(scoring, "load_profile", lambda *_args, **_kwargs: profile)
    return fake


@pytest.fixture
def session_id(database):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        session = InterviewSession(
            user_id=STUDENT, session_type="behavioral", status="in_progress", started_at=now,
            created_at=now, session_plan={"session_type": "behavioral", "questions": QUESTIONS},
        )
        db.add(session)
        db.commit()
        return session.id


@pytest.fixture
def client(ai, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: STUDENT)
    return TestClient(app)


@pytest.fixture
def queue(monkeypatch):
    """Queue mode. The list holds the tasks added, as the worker receives them."""
    monkeypatch.setattr(scoring_queue, "settings", replace(
        scoring_queue.settings,
        scoring_mode="queue",
        scoring_queue="projects/p/locations/l/queues/scoring",
        scoring_worker_url="https://worker.example.org",
        scoring_caller_account="caller@example.org",
    ))
    added = []

    def add_task(turn):
        # Read on another connection, so this fails if the answer isn't committed.
        saved = get_turn(turn["session_id"], turn["turn_index"])
        assert saved is not None and saved["answer_version"] == turn["answer_version"]
        added.append({key: turn[key] for key in ("session_id", "turn_index", "answer_version")})

    monkeypatch.setattr(scoring_queue, "add_task", add_task)
    return added


@pytest.fixture
def lines(caplog):
    caplog.set_level(logging.INFO, logger="app")
    caplog.handler.setFormatter(JsonFormatter())
    return lambda: [json.loads(line) for line in caplog.text.splitlines()]


def submit(client, session_id, index, answer_text, base_version=0):
    body = {"turn_index": index, "answer_text": answer_text, "base_version": base_version}
    response = client.post(f"/api/sessions/{session_id}/turns", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def finish(client, session_id, answer=None):
    response = client.post(f"/api/sessions/{session_id}/finish", json={"answer": answer})
    assert response.status_code == 200, response.text


def deliver(task):
    return TestClient(worker.app).post("/tasks/score", json=task)


def task(session_id, index=0, version=1):
    return {"session_id": session_id, "turn_index": index, "answer_version": version}


def status(session_id, index=0):
    return get_turn(session_id, index)["evaluation_status"]


def rate_limited():
    return APIError(429, {"error": {"message": MARKER}})


# The worker


def test_the_worker_has_none_of_the_apis_routes():
    assert {route.path for route in worker.app.routes} == {"/health", "/tasks/score"}
    assert TestClient(worker.app).get("/health").status_code == 200
    assert "/tasks/score" not in {route.path for route in app.routes}


def test_delivering_a_task_twice_saves_one_score(client, session_id, ai):
    submit(client, session_id, 0, "An answer")

    first = deliver(task(session_id))
    scored = get_turn(session_id, 0)
    second = deliver(task(session_id))

    assert (first.status_code, first.json()) == (200, {"result": "scored"})
    assert (second.status_code, second.json()) == (200, {"result": "skipped"})
    assert scored["evaluation_status"] == "scored"
    assert get_turn(session_id, 0) == scored
    assert ai.calls == 1


def test_a_task_that_is_no_longer_needed_makes_no_ai_call(client, session_id, ai):
    submit(client, session_id, 0, "First")
    submit(client, session_id, 0, "Second", 1)
    submit(client, session_id, 1, "")

    for stale in (
        task(session_id, 0, 1),
        task(session_id, 0, 3),
        task(session_id, 1),
        task(session_id, 2),
        task(str(uuid.uuid4())),
    ):
        response = deliver(stale)
        assert (response.status_code, response.json()) == (200, {"result": "skipped"})

    assert ai.calls == 0
    assert (status(session_id, 0), status(session_id, 1)) == ("pending", "not_needed")


def test_a_task_that_arrives_after_the_report_is_skipped(client, session_id, ai):
    submit(client, session_id, 0, "An answer")
    with SessionLocal() as db:
        db.add(SessionReport(
            session_id=session_id, overall=3, category_breakdown=[], strengths=[], growth_areas=[],
            recommended_next_steps=[], unscored_turns=[0], generated_at=datetime.now(timezone.utc),
        ))
        db.commit()

    response = deliver(task(session_id))

    assert (response.status_code, response.json()) == (200, {"result": "skipped"})
    assert (ai.calls, status(session_id)) == (0, "pending")


def test_a_score_for_an_answer_edited_meanwhile_is_dropped(client, session_id, ai, monkeypatch):
    submit(client, session_id, 0, "First")
    evaluate = scoring.evaluate_turn

    def edit_while_scoring(*args, **kwargs):
        submit(client, session_id, 0, "Second", 1)
        return evaluate(*args, **kwargs)

    monkeypatch.setattr(scoring, "evaluate_turn", edit_while_scoring)

    assert deliver(task(session_id)).status_code == 200
    turn = get_turn(session_id, 0)
    assert (turn["answer_version"], turn["evaluation"], turn["evaluation_status"]) == (
        2, None, "pending"
    )


@pytest.mark.parametrize(
    "error",
    [rate_limited(), APIError(503, {}), gemini_client.httpx.ConnectError(MARKER),
     gemini_client.AITimeoutError()],
    ids=["rate-limit", "provider-down", "network", "time-limit"],
)
def test_a_temporary_failure_stays_pending_and_then_succeeds(client, session_id, ai, lines, error):
    submit(client, session_id, 0, MARKER)
    ai.errors.append(error)

    response = deliver(task(session_id))

    assert response.status_code == 503
    # Cloud Tasks does the retrying, so one delivery makes one call.
    assert ai.calls == 1
    assert response.json()["request_id"] == response.headers["x-request-id"]
    assert status(session_id) == "pending"
    assert "scoring_postponed" in [line["event"] for line in lines()]
    assert MARKER not in json.dumps(lines()) + response.text

    assert deliver(task(session_id)).json() == {"result": "scored"}
    assert status(session_id) == "scored"


@pytest.mark.parametrize(
    "step",
    ["get_turn", "get_report_for_session", "get_session_with_plan", "load_profile", "save_score"],
)
def test_a_database_failure_is_tried_again(client, session_id, ai, monkeypatch, step):
    submit(client, session_id, 0, "An answer")

    def fail(*_args, **_kwargs):
        raise OperationalError(MARKER, {}, Exception(MARKER))

    with monkeypatch.context() as broken:
        broken.setattr(scoring, step, fail)
        response = deliver(task(session_id))

    assert response.status_code == 503
    assert MARKER not in response.text
    assert status(session_id) == "pending"


@pytest.mark.parametrize("problem", ["bad-request", "wrong-output"])
def test_a_permanent_failure_stops(client, session_id, ai, lines, problem):
    submit(client, session_id, 0, MARKER)
    if problem == "bad-request":
        ai.errors.append(APIError(400, {"error": {"message": MARKER}}))
    else:
        ai.parsed = False

    response = deliver(task(session_id))

    assert (response.status_code, response.json()) == (200, {"result": "failed"})
    assert status(session_id) == "failed"
    assert ai.calls == (1 if problem == "bad-request" else 2)
    written = lines()
    assert written[-1]["event"] == "request"
    assert {line["request_id"] for line in written if line["event"] == "ai_attempt"} == {
        response.headers["x-request-id"]
    }
    assert MARKER not in json.dumps(written)


def test_a_malformed_task_is_refused_without_quoting_it(database, ai):
    response = deliver({"session_id": MARKER, "turn_index": -1, "answer_version": 1})

    assert response.status_code == 422
    assert MARKER not in response.text
    assert ai.calls == 0


# The API in queue mode


def test_an_answer_is_queued_once_it_is_saved(client, session_id, queue, ai):
    submit(client, session_id, 0, "An answer")
    submit(client, session_id, 1, "")

    assert queue == [task(session_id)]
    # The browser still asks for a score. It gets the turn as it is.
    evaluated = client.post(f"/api/sessions/{session_id}/turns/0/evaluate")
    assert (evaluated.status_code, evaluated.json()["evaluation_status"]) == (200, "pending")
    assert ai.calls == 0

    assert deliver(queue[0]).json() == {"result": "scored"}
    evaluated = client.post(f"/api/sessions/{session_id}/turns/0/evaluate")
    assert evaluated.json()["evaluation_status"] == "scored"


def test_finishing_queues_pending_and_failed_answers(client, session_id, queue, ai):
    submit(client, session_id, 0, "Scored")
    submit(client, session_id, 1, "Failed")
    deliver(task(session_id, 0))
    ai.errors.append(APIError(400, {}))
    deliver(task(session_id, 1))
    assert status(session_id, 1) == "failed"
    queue.clear()

    finish(client, session_id, {"turn_index": 2, "answer_text": "Last", "base_version": 0})

    assert sorted(queue, key=lambda added: added["turn_index"]) == [
        task(session_id, 1), task(session_id, 2)
    ]


def test_a_failed_enqueue_still_saves_the_answer(client, session_id, queue, monkeypatch, lines):
    def no_connection():
        raise ConnectionError(MARKER)

    monkeypatch.setattr(scoring_queue, "add_task", REAL_ADD_TASK)
    monkeypatch.setattr(scoring_queue, "_get_session", no_connection)

    saved = submit(client, session_id, 0, MARKER)
    finish(client, session_id, {"turn_index": 1, "answer_text": "Last", "base_version": 0})

    assert (saved["answer_text"], saved["evaluation_status"]) == (MARKER, "pending")
    assert (status(session_id, 0), status(session_id, 1)) == ("pending", "pending")
    written = [line for line in lines() if line["event"] == "scoring_not_queued"]
    assert len(written) == 3  # once when submitted, twice when finished
    # The ones added from other threads carry the request's ID too.
    assert all(line["request_id"] for line in written)
    assert MARKER not in json.dumps(lines())


def test_a_refused_answer_is_not_queued(client, session_id, queue):
    submit(client, session_id, 0, "First")
    queue.clear()

    stale = {"turn_index": 0, "answer_text": "Stale", "base_version": 0}
    assert client.post(f"/api/sessions/{session_id}/turns", json=stale).status_code == 409
    assert queue == []


# Direct mode


def test_direct_mode_is_unchanged(client, session_id, ai, monkeypatch):
    monkeypatch.setattr(scoring_queue, "add_task", lambda _turn: pytest.fail("queued"))
    submit(client, session_id, 0, "An answer")
    ai.errors.extend(gemini_client.AITimeoutError() for _ in range(gemini_client.MAX_ATTEMPTS))

    # A temporary failure still marks the answer failed, and is reported.
    assert client.post(f"/api/sessions/{session_id}/turns/0/evaluate").status_code == 504
    assert status(session_id) == "failed"
    retried = client.post(f"/api/sessions/{session_id}/turns/0/evaluate")
    assert (retried.status_code, retried.json()["evaluation_status"]) == (200, "scored")
    finish(client, session_id, {"turn_index": 1, "answer_text": "Last", "base_version": 0})


# Reports


@pytest.fixture
def report(client, session_id, monkeypatch):
    """Asks for a report, and returns the status of each answer when it is written."""
    seen = []

    def generate_report(_session, turns, _profile):
        seen.extend(turn["evaluation_status"] for turn in turns)
        return SimpleNamespace(model_dump=dict)

    stored = {
        "overall": 3, "category_breakdown": [], "strengths": [], "growth_areas": [],
        "recommended_next_steps": ["One", "Two", "Three"],
    }
    monkeypatch.setattr(reports, "get_report_for_session", lambda _id: None)
    monkeypatch.setattr(reports, "get_student_profile", lambda _id: {})
    monkeypatch.setattr(reports, "build_student_profile", lambda _raw: None)
    monkeypatch.setattr(reports, "generate_report", generate_report)
    monkeypatch.setattr(reports, "write_report", lambda data: {**stored, **data})

    def ask():
        response = client.post(f"/api/reports/{session_id}")
        assert response.status_code == 200, response.text
        return seen

    return ask


@pytest.fixture
def clock(monkeypatch):
    """Time that passes only while waiting. ``on_sleep`` runs each time."""
    fake = SimpleNamespace(now=0.0, on_sleep=lambda: None)

    def sleep(seconds):
        fake.now += seconds
        fake.on_sleep()

    monkeypatch.setattr(scoring, "time", SimpleNamespace(monotonic=lambda: fake.now, sleep=sleep))
    return fake


def test_a_report_waits_for_the_worker(client, session_id, queue, ai, clock, report, database):
    finish(client, session_id, {"turn_index": 0, "answer_text": "Answer", "base_version": 0})

    def worker_finishes():
        # SQLite would refuse this write if the wait held a transaction open.
        if clock.now >= 3 and queue:
            deliver(queue.pop())

    clock.on_sleep = worker_finishes

    assert report() == ["scored"]
    assert clock.now == 3
    assert ai.calls == 1


def test_a_report_scores_what_is_left_after_a_bounded_wait(
    client, session_id, queue, ai, clock, report
):
    finish(client, session_id, {"turn_index": 0, "answer_text": "Answer", "base_version": 0})

    assert report() == ["scored"]
    assert clock.now == scoring.QUEUE_WAIT_SECONDS
    assert ai.calls == 1
    # The task arriving late changes nothing.
    assert deliver(queue[0]).json() == {"result": "skipped"}


def test_a_report_does_not_wait_for_failed_answers_or_in_direct_mode(
    client, session_id, ai, clock, report, request
):
    finish(client, session_id, {"turn_index": 0, "answer_text": "Answer", "base_version": 0})
    assert report() == ["scored"]

    request.getfixturevalue("queue")
    with SessionLocal() as db:
        db.execute(text("update interview_turns set evaluation_status = 'failed', evaluation = null"))
        db.commit()
    assert report() == ["scored", "scored"]
    assert clock.now == 0
