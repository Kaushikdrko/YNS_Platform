"""Feedback through the endpoints, with a fake provider and an in-memory store."""

import json

import pytest
from fastapi.testclient import TestClient

from app.api.reports import router as report_routes
from app.api.reports import service as reports
from app.api.sessions import router as session_routes
from app.api.sessions import scoring, service
from app.core.assistants import evaluator, reporter
from app.dependencies import get_current_student
from app.main import app
from app.services.profile_store import build_student_profile

ENDING = "and in the end nobody came to the second meeting"
LONG_ANSWER = "We talked about it for a while. " * 100 + ENDING + "."
QUESTION = {
    "id": "q1",
    "category": "values",
    "difficulty": "core",
    "text": "What have you done about it?",
    "intent": "purpose",
    "rubric_focus": ["specificity", "ownership"],
}
SESSION = {
    "id": "s1",
    "user_id": "student",
    "status": "completed",
    "session_type": "behavioral",
    "session_plan": {"session_type": "behavioral", "questions": [QUESTION]},
    "started_at": "2026-01-01T10:00:00Z",
    "created_at": "2026-01-01T10:00:00Z",
    "completed_at": "2026-01-01T10:05:00Z",
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: "student")
    monkeypatch.setattr(service, "get_session_with_plan", lambda _id: SESSION)
    return TestClient(app)


def turn(answer_text, evaluation=None):
    return {
        "session_id": "s1",
        "id": "t1",
        "turn_index": 0,
        "question": QUESTION,
        "answer_text": answer_text,
        "answer_version": 1,
        "evaluation_status": "pending" if evaluation is None else "scored",
        "evaluation": evaluation,
    }


def as_stored(value):
    """What comes back from a JSON column."""
    return json.loads(json.dumps(value))


def test_weak_answers_give_no_strengths_and_keep_a_quote_from_the_end(client, monkeypatch):
    saved_turn = turn(LONG_ANSWER)
    saved_report = {}

    def evaluate(**_kwargs):
        dimension = {"score": 1, "rationale": "r", "quote": None}
        return {
            "dimensions": [{**dimension, "name": name} for name in QUESTION["rubric_focus"]],
            "overall": 1,
            "notable_strengths": [],
            "notable_gaps": ["Name what you did."],
        }

    def write(**kwargs):
        assert ENDING in kwargs["contents"]
        return {
            "overall": 1,
            "category_breakdown": [],
            "strengths": [],
            "growth_areas": [
                {"text": "Say what you did next.", "quote": ENDING, "question_id": 1},
                {"text": "Add one person.", "quote": None, "question_id": 1},
            ],
            "recommended_next_steps": ["One", "Two", "Three"],
        }

    def save_score(_turn, evaluation, **_source):
        saved_turn.update(evaluation=as_stored(evaluation), evaluation_status="scored")

    def write_report(data, _turns):
        saved_report.update(as_stored(data))
        return saved_report

    profile = build_student_profile({"user_id": "student", "user_type": "college_student"})
    monkeypatch.setattr(evaluator, "call_gemini", evaluate)
    monkeypatch.setattr(reporter, "call_gemini", write)
    monkeypatch.setattr(scoring, "load_profile", lambda *_args, **_kwargs: profile)
    monkeypatch.setattr(scoring, "get_turns_for_session", lambda _id: [dict(saved_turn)])
    monkeypatch.setattr(scoring, "save_score", save_score)
    monkeypatch.setattr(reports, "get_turns_for_session", lambda _id: [dict(saved_turn)])
    monkeypatch.setattr(reports, "get_student_profile", lambda _id: {})
    monkeypatch.setattr(reports, "build_student_profile", lambda _raw: profile)
    monkeypatch.setattr(reports, "write_report", write_report)
    for module in (reports, report_routes):
        monkeypatch.setattr(module, "get_report_for_session", lambda _id: saved_report or None)

    written = client.post("/api/reports/s1")
    read = client.get("/api/reports/s1")

    assert written.status_code == 200, written.text
    assert read.json() == written.json()
    report = read.json()["report"]
    assert report["strengths"] == []
    assert report["growth_areas"][0]["quote"] == ENDING


def test_a_stored_report_with_plain_text_can_be_read(client, monkeypatch):
    stored = {
        "overall": 3,
        "category_breakdown": [{"category": "values", "score": 3, "notes": "n"}],
        "strengths": ["Old strength"],
        "growth_areas": ["Old growth area"],
        "recommended_next_steps": ["Old next step"],
        "unscored_turns": [],
    }
    monkeypatch.setattr(report_routes, "get_report_for_session", lambda _id: stored)

    response = client.get("/api/reports/s1")

    assert response.status_code == 200, response.text
    report = response.json()["report"]
    assert report["strengths"] == [{"text": "Old strength", "quote": None, "question_id": None}]
    assert report["growth_areas"][0]["text"] == "Old growth area"


def test_a_session_with_an_old_skill_name_can_be_read(client, monkeypatch):
    evaluation = {
        "dimensions": [{"name": "leadership", "score": 4, "rationale": "r", "quote": "I led"}],
        "overall": 4,
        "notable_strengths": ["a"],
        "notable_gaps": ["b"],
    }
    monkeypatch.setattr(
        session_routes, "get_turns_for_session", lambda _id: [turn("I led it.", evaluation)]
    )

    response = client.get("/api/sessions/s1")

    assert response.status_code == 200, response.text
    assert response.json()["turns"][0]["evaluation"] == evaluation
