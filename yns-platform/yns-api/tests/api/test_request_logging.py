"""Request IDs, error responses and what reaches the logs."""

import json
import logging
import re
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.api.sessions import router as sessions
from app.core.schemas.evaluation import TurnEvaluation
from app.core.schemas.student import StudentProfile
from app.dependencies import get_current_student
from app.log_config import JsonFormatter
from app.main import app
from app.services import gemini_client
from app.services.ai_errors import AIOutputError, AITimeoutError, AIUnavailableError

MARKER = "SYNTHETIC-STUDENT-MARKER-7f3a"


class Strict(BaseModel):
    number: int


def invalid_value():
    Strict(number=MARKER)


def chained():
    try:
        invalid_value()
    except ValueError as exc:
        raise RuntimeError(MARKER) from exc


def raiser(error):
    def endpoint():
        logging.getLogger("app.test").info("inside_endpoint")
        if callable(error):
            error()
        raise error

    return endpoint


FAILURES = {
    "crash": (invalid_value, 500),
    "chain": (chained, 500),
    "timeout": (AITimeoutError(), 504),
    "output": (AIOutputError(), 502),
    "unavailable": (AIUnavailableError(), 502),
    "database": (SQLAlchemyError(MARKER), 500),
    "missing": (HTTPException(status_code=404, detail="Session not found"), 404),
}


@pytest.fixture(scope="module")
def client():
    before = list(app.router.routes)
    for name, (error, _status) in FAILURES.items():
        # Sync endpoints, so they run in the thread pool like the real ones.
        app.add_api_route(f"/test-failure/{name}/{{item}}", raiser(error))
    yield TestClient(app)
    app.router.routes[:] = before


@pytest.fixture
def lines(caplog):
    """The log lines as they are written."""
    caplog.set_level(logging.INFO, logger="app")
    caplog.handler.setFormatter(JsonFormatter())
    return lambda: [json.loads(line) for line in caplog.text.splitlines()]


@pytest.mark.parametrize("name", FAILURES)
def test_errors_carry_the_request_id_and_log_no_values(client, lines, capsys, name):
    response = client.get(f"/test-failure/{name}/{MARKER}?q={MARKER}")

    assert response.status_code == FAILURES[name][1]
    request_id = response.headers["x-request-id"]
    assert re.fullmatch(r"[0-9a-f]{32}", request_id)
    assert response.json()["request_id"] == request_id
    assert MARKER not in response.text

    written = lines()
    assert {line["request_id"] for line in written} == {request_id}
    assert "inside_endpoint" in [line["event"] for line in written]
    assert written[-1]["event"] == "request"
    assert written[-1]["route"] == f"/test-failure/{name}/{{item}}"
    assert written[-1]["status"] == response.status_code
    assert MARKER not in json.dumps(written)
    captured = capsys.readouterr()
    assert MARKER not in captured.out + captured.err


def test_crash_log_says_where_it_happened(client, lines):
    client.get("/test-failure/chain/1")

    (crash,) = [line for line in lines() if line["event"] == "unhandled_error"]
    chain = crash["error"]["chain"]
    assert [link["type"] for link in chain] == ["RuntimeError", "ValidationError"]
    assert any("in invalid_value" in place for place in chain[1]["at"])


def test_a_caller_cannot_choose_the_request_id(client):
    response = client.get("/api/health", headers={"X-Request-ID": "forged\nline"})

    assert response.headers["x-request-id"] != "forged\nline"


def test_browser_can_read_the_id_of_a_crash(client):
    from app.config import settings

    origin = settings.cors_origins[0]
    response = client.get("/test-failure/crash/1", headers={"Origin": origin})

    assert response.headers["access-control-allow-origin"] == origin
    assert "X-Request-ID" in response.headers["access-control-expose-headers"]


def test_both_ai_calls_of_a_turn_log_the_request_id(client, lines, monkeypatch):
    """The live turn route runs them in its own thread pool."""
    question = {
        "id": "q1",
        "text": "What problem do you want to solve?",
        "category": "values",
        "difficulty": "warmup",
        "intent": "purpose",
        "rubric_focus": ["specificity"],
    }
    session = {"user_id": "student", "session_plan": {"questions": [question]}}
    monkeypatch.setattr(sessions, "get_session_with_plan", lambda _id: session)
    profile = StudentProfile.model_construct(target_role=None, goals=[])
    monkeypatch.setattr(sessions, "_load_profile", lambda *_args, **_kwargs: profile)
    monkeypatch.setattr(sessions, "get_last_n_turns", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(sessions, "write_turn", lambda _turn: None)
    monkeypatch.setattr(sessions, "update_session_status", lambda *_args: None)

    def generate_content(*, config, **_kwargs):
        if config.response_schema is TurnEvaluation:
            parsed = TurnEvaluation(
                dimensions=[], overall=3, notable_strengths=["a"], notable_gaps=["b"]
            )
        else:
            parsed = config.response_schema(
                action="ACKNOWLEDGE_AND_ADVANCE", response_text="Thanks."
            )
        return SimpleNamespace(parsed=parsed, usage_metadata=None)

    provider = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(gemini_client, "get_genai_client", lambda: provider)
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: "student")

    response = client.post(
        "/api/sessions/s1/turns", json={"turn_index": 0, "answer_text": MARKER}
    )

    assert response.status_code == 200
    attempts = [line for line in lines() if line["event"] == "ai_attempt"]
    assert sorted(line["task"] for line in attempts) == [
        "evaluate_answer",
        "interviewer_reply",
    ]
    assert {line["request_id"] for line in attempts} == {response.headers["x-request-id"]}
