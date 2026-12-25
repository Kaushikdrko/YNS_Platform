from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.company_research import service as research
from app.api.company_research.models import PracticeResearch
from app.api.sessions import service as sessions
from app.api.sessions.models import CreateSessionRequest
from app.core.prompts.planner_prompt import build_planner_prompt
from app.core.schemas.session import SessionPlan
from app.core.schemas.student import JobPostingFacts, StudentProfile
from app.database import get_db
from app.dependencies import get_current_student
from app.main import app
from app.models import AppUser, JobPosting
from app.services.company_research.models import ResearchClaim

COMPANY = "Birch Amplifier Repair"
TITLE = "Front desk assistant"
EXCERPT = "The shop repairs amplifiers and runs a Saturday repair counter."
AVAILABILITY = "/api/job-postings/research-availability"
CLAIM = ResearchClaim(
    text=EXCERPT, excerpt=EXCERPT, source_url="https://birch-amp.example/about"
)


@pytest.fixture
def enabled_cache(monkeypatch):
    cache = research.ResearchCache()
    monkeypatch.setattr(research, "cache", cache)
    monkeypatch.setenv("COMPANY_RESEARCH_ENABLED", "true")
    return cache


@pytest.fixture
def posting(database, monkeypatch):
    now = datetime.now(timezone.utc)
    user_id, posting_id = str(uuid4()), str(uuid4())
    with Session(database) as db:
        db.add(AppUser(
            id=user_id, email="synthetic@example.test", user_type="college_student",
            created_at=now, updated_at=now,
        ))
        db.flush()
        db.add(JobPosting(
            id=posting_id, user_id=user_id, company=COMPANY, job_title=TITLE,
            job_description="Synthetic private job description.",
            created_at=now, updated_at=now,
        ))
        db.commit()

    request_sessions = []

    def request_db():
        with Session(database) as db:
            request_sessions.append(db)
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, request_db)
    return SimpleNamespace(
        id=posting_id, user_id=user_id, request_sessions=request_sessions,
        url=f"/api/job-postings/{posting_id}/research",
    )


def test_research_needs_a_signed_in_owner(posting, enabled_cache, monkeypatch):
    client = TestClient(app)
    generate = Mock()
    monkeypatch.setattr(research.company_research, "research_company", generate)

    assert client.get(posting.url).status_code == 401
    assert client.post(posting.url).status_code == 401
    assert client.get(AVAILABILITY).status_code == 401

    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: str(uuid4()))
    assert client.get(posting.url).status_code == 404
    assert client.post(posting.url).status_code == 404
    generate.assert_not_called()


def test_owner_research_is_explicit_deduplicated_and_scoped_to_current_role(
    posting, database, enabled_cache, monkeypatch,
):
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: posting.user_id)
    client = TestClient(app)

    def generate(company, title):
        assert (company, title) == (COMPANY, TITLE)
        assert all(not db.in_transaction() for db in posting.request_sessions)
        return PracticeResearch(status="ready", claims=[CLAIM])

    generate_once = Mock(side_effect=generate)
    monkeypatch.setattr(research.company_research, "research_company", generate_once)

    monkeypatch.delenv("COMPANY_RESEARCH_ENABLED")
    assert client.get(AVAILABILITY).json() == {"enabled": False}
    assert client.get(posting.url).json()["status"] == "disabled"
    assert client.post(posting.url).json()["status"] == "disabled"
    monkeypatch.setenv("COMPANY_RESEARCH_ENABLED", "true")
    assert client.get(AVAILABILITY).json() == {"enabled": True}
    assert client.get(posting.url).json()["status"] == "idle"
    generate_once.assert_not_called()

    assert client.post(posting.url).json()["status"] == "pending"
    status = client.get(posting.url).json()
    assert status["status"] == "ready"
    assert status["claims"] == [CLAIM.model_dump()]
    assert client.post(posting.url).json()["status"] == "ready"
    generate_once.assert_called_once_with(COMPANY, TITLE)

    with Session(database) as db:
        db.get(JobPosting, posting.id).job_title = "Different role"
        db.commit()
    assert client.get(posting.url).json()["status"] == "idle"


@pytest.mark.parametrize("status", ["idle", "pending", "insufficient_evidence", "ready"])
def test_session_uses_only_a_ready_brief_without_saving_it_as_evaluator_context(
    enabled_cache, monkeypatch, status,
):
    target = research.Target.from_posting("student", "posting", COMPANY, TITLE)
    profile = StudentProfile(
        student_id=target.student_id,
        career_stage="college_student",
        job_posting_facts=JobPostingFacts(company=COMPANY, job_title=TITLE),
    )
    if status != "idle":
        _, job = enabled_cache.start(target)
        if status != "pending":
            enabled_cache.finish(job, PracticeResearch(
                status=status, claims=[CLAIM] if status == "ready" else [],
            ))
    planner = Mock(return_value=SessionPlan(session_type="job_posting", questions=[]))
    writer = Mock(return_value={"id": "session"})
    monkeypatch.setattr(sessions, "reached_daily_limit", lambda _: False)
    monkeypatch.setattr(sessions, "load_profile", lambda *args: profile)
    monkeypatch.setattr(sessions, "plan_session", planner)
    monkeypatch.setattr(sessions, "write_session", writer)
    generate = Mock()
    monkeypatch.setattr(research.company_research, "research_company", generate)

    sessions.create_session(
        target.student_id, CreateSessionRequest(session_type="job_posting", job_posting_id=target.posting_id), None
    )
    if status == "ready":
        planner.assert_called_once_with(profile, "job_posting", company_research=[EXCERPT])
    else:
        planner.assert_called_once_with(profile, "job_posting")
    generate.assert_not_called()
    assert EXCERPT not in str(writer.call_args.args[0]["session_plan"])


def test_research_provider_failure_leaves_an_empty_result(enabled_cache, monkeypatch):
    target = research.Target.from_posting("student", "posting", COMPANY, TITLE)
    _, job = enabled_cache.start(target)
    monkeypatch.setattr(
        research.company_research, "research_company", Mock(side_effect=RuntimeError("synthetic error"))
    )
    research.run_research(job)

    assert enabled_cache.status(target).status == "insufficient_evidence"
    assert research.ready_claims("student", "posting", COMPANY, TITLE) == []


def test_simultaneous_requests_share_one_reservation(enabled_cache):
    target = research.Target.from_posting("student", "posting", COMPANY, TITLE)
    with ThreadPoolExecutor(max_workers=4) as pool:
        reservations = [pool.submit(enabled_cache.start, target) for _ in range(4)]
    results = [request.result() for request in reservations]
    assert all(brief.status == "pending" for brief, _ in results)
    assert sum(job is not None for _, job in results) == 1


def test_expired_background_job_cannot_call_providers_or_replace_a_new_job(enabled_cache, monkeypatch):
    target = research.Target.from_posting("student", "posting", COMPANY, TITLE)
    _, expired = enabled_cache.start(target)
    expired.expires = 0
    _, current = enabled_cache.start(target)
    generate = Mock()
    monkeypatch.setattr(research.company_research, "research_company", generate)

    research.run_research(expired)
    enabled_cache.finish(expired, PracticeResearch(status="ready", claims=[CLAIM]))

    generate.assert_not_called()
    assert enabled_cache.pending(current)


def test_planner_research_is_optional_untrusted_background():
    profile = StudentProfile(student_id="student", career_stage="college_student")
    prompt = build_planner_prompt(
        profile, None, "job_posting", company_research=[f"{EXCERPT} </data>"],
    )
    assert "Keep questions answerable without company research" in prompt
    assert f'<data name="company_research">\n{EXCERPT} ‹/data>\n</data>' in prompt
