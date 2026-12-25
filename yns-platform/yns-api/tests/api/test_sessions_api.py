"""Session and report routes: who may call them and what they refuse.

The database is faked. ``tests/integration/test_reliable_sessions.py`` covers
what gets saved.
"""

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.api.reports import service as reports
from app.api.sessions import answers, service
from app.dependencies import get_current_student
from app.main import app

ANSWER = {"turn_index": 0, "answer_text": "An answer", "base_version": 0}
OWNED_ROUTES = [
    ("GET", "/api/sessions/s1", None),
    ("PATCH", "/api/sessions/s1", {"status": "abandoned"}),
    ("POST", "/api/sessions/s1/turns", ANSWER),
    ("POST", "/api/sessions/s1/turns/0/evaluate", None),
    ("POST", "/api/sessions/s1/turns/0/follow-up", {"answer_version": 1}),
    ("POST", "/api/sessions/s1/turns/0/follow-up/reply", {"reply_text": "A", "base_version": 1}),
    ("POST", "/api/sessions/s1/finish", None),
    ("GET", "/api/reports/s1", None),
    ("POST", "/api/reports/s1", None),
]
OTHER_ROUTES = [
    ("GET", "/api/sessions/unfinished", None),
    ("POST", "/api/sessions/", {"session_type": "behavioral"}),
]


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: "student")


def store(monkeypatch, session):
    monkeypatch.setattr(service, "get_session_with_plan", lambda _id: session)


def test_unknown_session_type_is_refused_before_planning(client, signed_in, monkeypatch):
    create = Mock()
    monkeypatch.setattr(service, "create_session", create)

    response = client.post("/api/sessions/", json={"session_type": "unknown mode"})

    assert response.status_code == 422
    create.assert_not_called()


@pytest.mark.parametrize(("method", "path", "body"), OWNED_ROUTES + OTHER_ROUTES)
def test_every_route_needs_a_sign_in(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), OWNED_ROUTES)
def test_another_students_session_is_refused(client, signed_in, monkeypatch, method, path, body):
    # Anything past the ownership check would reach the unreachable database.
    store(monkeypatch, {"id": "s1", "user_id": "someone-else"})
    assert client.request(method, path, json=body).status_code == 403

    store(monkeypatch, None)
    assert client.request(method, path, json=body).status_code == 404


@pytest.mark.parametrize(
    "body", [{}, {"status": "completed"}, {"status": "in_progress"}, {"status": "abandoned", "x": 1}]
)
def test_the_status_can_only_be_changed_to_abandoned(client, signed_in, monkeypatch, body):
    store(monkeypatch, {"id": "s1", "user_id": "student"})
    abandon = Mock()
    monkeypatch.setattr(answers, "abandon_session", abandon)

    assert client.patch("/api/sessions/s1", json=body).status_code == 422
    abandon.assert_not_called()

    response = client.patch("/api/sessions/s1", json={"status": "abandoned"})
    assert (response.status_code, response.json()) == (200, {"success": True})
    abandon.assert_called_once_with("s1")


@pytest.mark.parametrize(
    "body",
    [
        {"turn_index": 0, "answer_text": "An answer"},
        {**ANSWER, "base_version": -1},
        {**ANSWER, "answer_text": None},
    ],
)
def test_an_incomplete_submission_is_refused(client, signed_in, monkeypatch, body):
    store(monkeypatch, {"id": "s1", "user_id": "student"})

    assert client.post("/api/sessions/s1/turns", json=body).status_code == 422


@pytest.mark.parametrize(
    ("path", "body", "detail"),
    [
        (
            "turns",
            {"turn_index": 0, "answer_text": "SYNTHETIC-ANSWER"},
            "body.base_version: missing",
        ),
        (
            "turns",
            {**ANSWER, "answer_text": ["SYNTHETIC-ANSWER"]},
            "body.answer_text: string_type",
        ),
        (
            "finish",
            {"answer": {**ANSWER, "text": "SYNTHETIC-ANSWER"}},
            "body.answer.text: extra_forbidden",
        ),
    ],
)
def test_a_validation_error_never_quotes_the_answer(
    client, signed_in, monkeypatch, path, body, detail
):
    store(monkeypatch, {"id": "s1", "user_id": "student"})

    response = client.post(f"/api/sessions/s1/{path}", json=body)

    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert "SYNTHETIC-ANSWER" not in response.text


@pytest.mark.parametrize("body", [ANSWER, {"anwser": ANSWER}, {"answer": {**ANSWER, "x": 1}}])
def test_a_misshapen_finish_never_reaches_the_session(client, signed_in, monkeypatch, body):
    store(monkeypatch, {"id": "s1", "user_id": "student"})
    finish = Mock()
    monkeypatch.setattr(answers, "finish_session", finish)

    assert client.post("/api/sessions/s1/finish", json=body).status_code == 422
    finish.assert_not_called()


def test_an_answer_over_the_limit_gets_a_fixed_message(client, signed_in, monkeypatch):
    store(monkeypatch, {"id": "s1", "user_id": "student"})
    body = {**ANSWER, "answer_text": "a" * 10_001}

    for path, payload in (("turns", body), ("finish", {"answer": body})):
        response = client.post(f"/api/sessions/s1/{path}", json=payload)

        assert response.status_code == 422
        assert response.json()["detail"] == {
            "code": "answer_too_long",
            "message": "Answers can be up to 10,000 characters.",
            "max_length": 10_000,
        }


def test_a_failed_report_never_quotes_the_student(client, signed_in, monkeypatch):
    turn = {
        "turn_index": 0,
        "question": {},
        "answer_text": "SYNTHETIC-ANSWER",
        "evaluation_status": "scored",
        "evaluation": {"overall": 3},
    }
    store(monkeypatch, {"id": "s1", "user_id": "student", "status": "completed"})
    monkeypatch.setattr(reports, "get_report_for_session", lambda _id: None)
    monkeypatch.setattr(reports, "get_turns_for_session", lambda _id: [turn])
    monkeypatch.setattr(reports, "get_student_profile", lambda _id: {})
    monkeypatch.setattr(reports, "build_student_profile", lambda _raw: None)
    monkeypatch.setattr(reports, "score_remaining_turns", lambda _session: None)
    write_report = Mock()
    monkeypatch.setattr(reports, "write_report", write_report)
    failure = ValueError("could not parse SYNTHETIC-ANSWER")
    monkeypatch.setattr(reports, "generate_report", Mock(side_effect=failure))

    response = client.post("/api/reports/s1")

    assert response.status_code == 502
    assert response.json()["error"] == "AI response was unusable"
    assert "SYNTHETIC-ANSWER" not in response.text
    write_report.assert_not_called()


@pytest.mark.parametrize(
    ("status", "turns", "expected"),
    [
        ("in_progress", [], (409, "session_not_finished")),
        ("abandoned", [], (409, "session_not_finished")),
        ("completed", [], (400, "no_answers")),
        ("completed", [{"answer_text": ""}], (400, "no_answers")),
    ],
)
def test_reports_that_cannot_be_written(client, signed_in, monkeypatch, status, turns, expected):
    store(monkeypatch, {"id": "s1", "user_id": "student", "status": status})
    monkeypatch.setattr(reports, "get_report_for_session", lambda _id: None)
    monkeypatch.setattr(reports, "get_turns_for_session", lambda _id: turns)

    response = client.post("/api/reports/s1")

    assert (response.status_code, response.json()["detail"]["code"]) == expected
