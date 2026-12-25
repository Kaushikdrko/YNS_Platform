"""An interview on SQLite with a fake Gemini client, for tests of the whole API.

SQLite has no row locks, so simultaneous requests are in tests/integration.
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
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.api.reports import service as reports
from app.api.sessions import scoring
from app.core.assistants.interviewer import InterviewerResponse
from app.core.schemas.evaluation import TurnEvaluation
from app.core.schemas.report import NewSessionReport
from app.core.schemas.student import StudentProfile
from app.database import SessionLocal
from app.dependencies import get_current_student
from app.log_config import JsonFormatter
from app.main import app
from app.models import InterviewSession
from app.services import gemini_client, scoring_queue
from app.services.session_store import get_turn
from tests.sqlite_tables import create_tables

STUDENT = str(uuid.uuid4())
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
        create_tables(connection)
    monkeypatch.setitem(SessionLocal.kw, "bind", engine)
    yield engine
    engine.dispose()


@pytest.fixture
def ai(monkeypatch):
    """A fake Gemini client. ``errors`` are raised first, one for each attempt.

    ``calls`` counts scoring. ``asked`` holds each prompt sent to the interviewer, and
    ``suggest`` is what it answers, which can change something first. ``report_calls`` and
    ``report_errors`` are the same for reports, and ``while_reporting`` runs during each.
    """
    fake = SimpleNamespace(
        calls=0, errors=deque(), parsed=True, asked=[],
        report_calls=0, report_errors=deque(), while_reporting=lambda: None,
    )
    fake.suggest = lambda: ("ACKNOWLEDGE_AND_ADVANCE", "On to the next one.")

    def generate_content(*, contents, config, **_kwargs):
        if config.response_schema is InterviewerResponse:
            fake.asked.append(contents[0])
            action, response_text = fake.suggest()
            suggestion = InterviewerResponse(action=action, response_text=response_text)
            return SimpleNamespace(parsed=suggestion, usage_metadata=None)
        if config.response_schema is NewSessionReport:
            fake.report_calls += 1
            fake.while_reporting()
            if fake.report_errors:
                raise fake.report_errors.popleft()
            point = {"text": "Say more.", "quote": None, "question_id": 1}
            return SimpleNamespace(usage_metadata=None, parsed=NewSessionReport(
                overall=3, category_breakdown=[], strengths=[], growth_areas=[point, point],
                recommended_next_steps=["One", "Two", "Three"],
            ))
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
    raw_profile = {"user_id": STUDENT, "user_type": "college_student"}
    monkeypatch.setattr(reports, "get_student_profile", lambda _id: raw_profile)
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
def report_queue():
    """The report tasks added in queue mode, as the worker receives them."""
    return []


@pytest.fixture
def queue(monkeypatch, report_queue):
    """Queue mode. The list holds the scoring tasks added, as the worker receives them."""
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
    monkeypatch.setattr(
        scoring_queue, "add_report_task",
        lambda session_id: report_queue.append({"session_id": session_id}),
    )
    return added


@pytest.fixture
def lines(caplog):
    caplog.set_level(logging.INFO, logger="app")
    caplog.handler.setFormatter(JsonFormatter())
    return lambda: [json.loads(line) for line in caplog.text.splitlines()]
