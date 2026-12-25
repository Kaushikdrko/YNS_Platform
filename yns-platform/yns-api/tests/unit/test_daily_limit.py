"""The daily limit, evaluation sources and history queries.

These run the real queries on SQLite. Locking and simultaneous starts need
Postgres: see tests/integration/test_reliable_sessions.py.
"""

import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool

from app.api.sessions import service
from app.api.sessions.models import CreateSessionRequest
from app.database import SessionLocal
from app.dependencies import get_current_student
from app.main import app
from app.models import InterviewSession, InterviewTurn
from app.services import session_store

USER = str(uuid.uuid4())
BODY = CreateSessionRequest(session_type="behavioral")
NOW = datetime.now(timezone.utc)


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kwargs):
    return "JSON"


@pytest.fixture
def database(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def add_postgres_functions(connection, _record):
        connection.create_function("hashtext", 1, lambda value: 1)
        connection.create_function("pg_advisory_xact_lock", 1, lambda value: None)

    with engine.begin() as connection:
        # Without the Postgres server defaults, which SQLite cannot read.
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
    monkeypatch.setitem(SessionLocal.kw, "bind", engine)
    monkeypatch.setattr(session_store, "settings", replace(session_store.settings, daily_session_limit=2))
    yield engine
    engine.dispose()


def session_data(key=None, user=USER):
    return {
        "user_id": user,
        "session_type": "behavioral",
        "status": "in_progress",
        "session_plan": {"session_type": "behavioral", "questions": []},
        "creation_key": key,
    }


def add_session(created_at):
    with SessionLocal() as db:
        db.add(InterviewSession(**session_data(), started_at=created_at, created_at=created_at))
        db.commit()


def test_saving_stops_at_the_limit_but_returns_a_saved_key(database):
    first = session_store.write_session(session_data("key-1"))
    assert session_store.write_session(session_data("key-2")) is not None

    assert session_store.write_session(session_data("key-3")) is None
    assert session_store.write_session(session_data()) is None
    assert session_store.write_session(session_data("key-1"))["id"] == first["id"]
    assert session_store.write_session(session_data(user=str(uuid.uuid4()))) is not None


def test_only_sessions_since_midnight_central_count(database):
    zone = session_store.DAILY_LIMIT_ZONE
    midnight = datetime.combine(
        datetime.now(zone).date(), datetime.min.time(), zone
    ).astimezone(timezone.utc)
    for _ in range(2):
        add_session(midnight - timedelta(seconds=1))
    assert not session_store.reached_daily_limit(USER)

    for _ in range(2):
        add_session(midnight)
    assert session_store.reached_daily_limit(USER)


def test_a_refused_start_makes_no_ai_call(database, monkeypatch):
    add_session(datetime.now(timezone.utc))
    add_session(datetime.now(timezone.utc))
    plan, profile = Mock(), Mock()
    monkeypatch.setattr(service, "plan_session", plan)
    monkeypatch.setattr(service, "load_profile", profile)
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: USER)

    response = TestClient(app).post("/api/sessions/", json={"session_type": "behavioral"})

    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "daily_limit_reached"
    assert "midnight Central Time" in response.json()["detail"]["message"]
    plan.assert_not_called()
    profile.assert_not_called()


def test_a_key_saved_during_the_check_is_returned_not_refused(monkeypatch):
    lookups = Mock(side_effect=[None, {"id": "s1"}])
    monkeypatch.setattr(service, "get_session_by_creation_key", lookups)
    monkeypatch.setattr(service, "reached_daily_limit", lambda _user: True)

    assert service.create_session(USER, BODY, "key-1") == {"id": "s1"}


def test_a_start_that_loses_the_last_place_is_refused(monkeypatch):
    monkeypatch.setattr(service, "reached_daily_limit", lambda _user: False)
    monkeypatch.setattr(service, "load_profile", Mock())
    monkeypatch.setattr(service, "plan_session", Mock())
    monkeypatch.setattr(service, "write_session", lambda _data: None)

    with pytest.raises(HTTPException) as refused:
        service.create_session(USER, BODY, None)

    assert refused.value.status_code == 429


def add_answered_session(index):
    session_id = str(uuid.uuid4())
    created = NOW - timedelta(minutes=index)
    with SessionLocal() as db:
        data = {**session_data(), "status": "completed"}
        db.add(InterviewSession(id=session_id, **data, started_at=created, created_at=created))
        db.add(InterviewTurn(
            session_id=session_id, turn_index=0, question={}, answer_text="An answer", created_at=created
        ))
        db.commit()


@pytest.mark.parametrize("query", ["", "?q=answer"])
def test_history_uses_the_same_queries_for_10_and_100_sessions(database, monkeypatch, query):
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: USER)
    client = TestClient(app)
    statements = []
    counts = []
    saved = 0
    event.listen(database, "before_cursor_execute", lambda *args: statements.append(args[2]))
    for total in (10, 100):
        for index in range(saved, total):
            add_answered_session(index)
        saved = total
        statements.clear()

        sessions = client.get(f"/api/sessions/{query}").json()["sessions"]

        assert len(sessions) == total
        assert {session["answered_count"] for session in sessions} == {1}
        counts.append(len(statements))

    assert counts == [2, 2]


def test_a_score_records_its_prompt_version_and_model(database):
    add_answered_session(0)
    with database.connect() as connection:
        session_id = connection.scalar(text("select id from interview_sessions"))
    turn = session_store.get_turns_for_session(session_id)[0]

    session_store.save_score(turn, {"overall": 3}, prompt_version="7", model="fake-model")

    with database.connect() as connection:
        source = connection.scalar(select(InterviewTurn.evaluation_source))
    assert source == {"prompt_version": "7", "model": "fake-model", "answer_version": 1}
