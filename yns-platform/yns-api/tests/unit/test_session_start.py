"""Repeated creation keys, and the resume and job posting parsing a start can do."""

from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from google.genai.errors import APIError
from sqlalchemy import select

from app.api.sessions import service
from app.api.sessions.models import CreateSessionRequest
from app.core.schemas.session import SessionPlan
from app.core.schemas.student import StudentProfile
from app.database import SessionLocal
from app.dependencies import get_current_student
from app.main import app
from app.models import InterviewSession, UsageCount
from app.services import rate_limits, session_store
from app.services.ai_errors import AIBusyError
from tests.unit.test_daily_limit import USER, database, session_data  # noqa: F401

SETTINGS = {"session_type": "behavioral"}
OTHER_SETTINGS = {"session_type": "technical"}


@pytest.fixture
def client(database, monkeypatch):  # noqa: F811
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: USER)
    return TestClient(app)


@pytest.fixture
def planner(monkeypatch):
    """Planning without a profile or an AI call."""
    profile = StudentProfile.model_construct(job_posting_facts=None)
    monkeypatch.setattr(service, "load_profile", lambda *_args: profile)
    plan = Mock(side_effect=lambda *_args: SessionPlan(session_type="behavioral", questions=[]))
    monkeypatch.setattr(service, "plan_session", plan)
    return plan


def start(client, body=SETTINGS, key="key-1"):
    return client.post("/api/sessions/", json=body, headers={"Idempotency-Key": key})


def assert_conflict(response):
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "idempotency_key_reused"


def saved_hashes():
    with SessionLocal() as db:
        return list(db.scalars(select(InterviewSession.creation_hash)))


def test_the_hash_is_of_the_settings_not_how_they_were_written():
    plain = CreateSessionRequest(session_type="behavioral")
    spelled_out = CreateSessionRequest(job_posting_id=None, use_job_posting=True, session_type="behavioral")

    assert plain.settings_hash() == spelled_out.settings_hash()
    for changed in ({"session_type": "technical"}, {"use_job_posting": False}, {"job_posting_id": "p1"}):
        assert CreateSessionRequest(**{**SETTINGS, **changed}).settings_hash() != plain.settings_hash()


def test_a_field_added_later_keeps_old_hashes():
    class Longer(CreateSessionRequest):
        question_count: int = 5

    assert Longer(**SETTINGS).settings_hash() == CreateSessionRequest(**SETTINGS).settings_hash()
    assert Longer(**SETTINGS, question_count=3).settings_hash() != Longer(**SETTINGS).settings_hash()


def test_the_same_key_and_settings_return_the_first_session(client, planner):
    first = start(client)

    assert start(client).json() == first.json()
    assert planner.call_count == 1
    assert saved_hashes() == [CreateSessionRequest(**SETTINGS).settings_hash()]


def test_the_same_key_with_other_settings_is_refused(client, planner):
    start(client)

    assert_conflict(start(client, OTHER_SETTINGS))
    assert planner.call_count == 1
    assert len(saved_hashes()) == 1


def test_a_key_saved_during_the_limit_check_is_compared(client, planner, monkeypatch):
    def save_meanwhile(_user):
        session_store.write_session({**session_data("key-1"), "creation_hash": "1:other"})
        return True

    monkeypatch.setattr(service, "reached_daily_limit", save_meanwhile)

    assert_conflict(start(client))
    planner.assert_not_called()


def test_a_key_saved_during_planning_is_compared(client, planner):
    def save_meanwhile(*_args):
        session_store.write_session({**session_data("key-1"), "creation_hash": "1:other"})
        return SessionPlan(session_type="behavioral", questions=[])

    planner.side_effect = save_meanwhile

    assert_conflict(start(client))
    assert saved_hashes() == ["1:other"]


@pytest.mark.parametrize("saved_hash", [None, "0:from-an-older-form"])
def test_a_row_without_a_comparable_hash_is_returned(client, planner, saved_hash):
    saved = session_store.write_session({**session_data("key-1"), "creation_hash": saved_hash})

    assert start(client, OTHER_SETTINGS).json()["session_id"] == saved["id"]


def test_a_start_without_a_key_stores_no_hash(client, planner):
    client.post("/api/sessions/", json=SETTINGS)

    assert saved_hashes() == [None]


RATE_LIMITED = APIError(429, {"error": {"message": "Quota", "status": "RESOURCE_EXHAUSTED"}})


@pytest.fixture
def resume(monkeypatch):
    """A PDF resume that has not been parsed. Returns the parser."""
    row = {"id": "r1", "file_name": "cv.pdf", "mime_type": "application/pdf"}
    monkeypatch.setattr(service, "get_latest_resume_metadata", lambda _user: row)
    monkeypatch.setattr(service, "download_resume_bytes", lambda *_args: (row, b"%PDF"))
    monkeypatch.setattr(service, "write_resume_extracted_text", Mock())
    parse = Mock()
    parse.return_value.model_dump_json.return_value = "{}"
    monkeypatch.setattr(service, "parse_resume_pdf", parse)
    return parse


def uses():
    with SessionLocal() as db:
        return db.scalar(select(UsageCount.used).where(UsageCount.action == rate_limits.RESUME))


def test_a_resume_parsed_by_a_start_counts_against_the_hourly_limit(client, planner, resume):
    assert start(client, {"session_type": "resume"}).status_code == 200

    assert uses() == 1
    resume.assert_called_once()


def test_a_used_up_limit_skips_the_parse_and_starts_anyway(client, planner, resume, monkeypatch):
    monkeypatch.setattr(service.rate_limits, "use", Mock(side_effect=rate_limits.LimitReachedError(60)))

    assert start(client, {"session_type": "resume"}).status_code == 200

    resume.assert_not_called()
    planner.assert_called_once()


@pytest.mark.parametrize("error", [AIBusyError(), RATE_LIMITED])
def test_a_busy_resume_parse_is_answered_as_busy(client, planner, resume, error):
    resume.side_effect = error

    response = start(client, {"session_type": "resume"})

    assert response.status_code == 503
    assert response.json()["code"] == "ai_busy"
    assert response.headers["Retry-After"]
    planner.assert_not_called()


@pytest.mark.parametrize("error", [AIBusyError(), RATE_LIMITED])
def test_a_busy_job_posting_parse_is_not_turned_into_another_error(monkeypatch, error):
    raw = {"user_id": USER, "user_type": "college_student", "job_posting_id": "p1",
           "job_posting_description": "Survey the park."}
    monkeypatch.setattr(service, "get_student_profile", lambda *_args: raw)
    monkeypatch.setattr(service, "parse_job_posting_text", Mock(side_effect=error))

    with pytest.raises(type(error)):
        service.load_profile(USER, job_posting_id="p1")


def test_another_resume_parse_failure_is_still_a_502(database, resume):  # noqa: F811
    resume.side_effect = RuntimeError("broken")

    with pytest.raises(HTTPException) as failed:
        service._ensure_resume_ready_for_session(USER)

    assert failed.value.status_code == 502
