"""Seeing, changing and clearing the purpose. Runs the real queries on SQLite."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app.database import SessionLocal
from app.dependencies import get_current_student
from app.main import app
from app.models import CareerProfile
from app.schemas.onboarding import MAX_PROBLEM_LENGTH

STUDENT = str(uuid.uuid4())
OTHER = str(uuid.uuid4())
THEN = datetime(2026, 1, 1, tzinfo=timezone.utc)
URL = "/api/profile/purpose"


@pytest.fixture
def database(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    columns = ", ".join(column.name for column in CareerProfile.__table__.columns)
    with engine.begin() as connection:
        connection.execute(text(f"create table career_profiles ({columns})"))
    monkeypatch.setitem(SessionLocal.kw, "bind", engine)
    yield engine
    engine.dispose()


@pytest.fixture
def client(monkeypatch, database):
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: STUDENT)
    return TestClient(app)


def add_profile(user=STUDENT, purpose="Old answer", created=THEN):
    with SessionLocal() as db:
        db.add(CareerProfile(
            user_id=user, major="Biology", grade_level="12", problem_to_solve=purpose,
            created_at=created, updated_at=created,
        ))
        db.commit()


def rows(database):
    with database.connect() as connection:
        found = connection.execute(text("select * from career_profiles order by created_at"))
        return [dict(row) for row in found.mappings()]


def test_shows_and_changes_only_the_newest_profile(client, database):
    add_profile(purpose="Older row", created=THEN - timedelta(days=1))
    add_profile()
    assert client.get(URL).json() == {"problem_to_solve": "Old answer"}
    older, newest = rows(database)

    response = client.put(URL, json={"problem_to_solve": "  Clean water \n"})

    assert response.json() == {"problem_to_solve": "Clean water"}
    assert client.get(URL).json() == {"problem_to_solve": "Clean water"}
    older_after, newest_after = rows(database)
    assert older_after == older
    changed = {name for name in newest if newest[name] != newest_after[name]}
    assert changed == {"problem_to_solve", "updated_at"}


@pytest.mark.parametrize("blank", ["", "   \n ", None])
def test_blank_clears_it(client, database, blank):
    add_profile()

    assert client.put(URL, json={"problem_to_solve": blank}).json() == {"problem_to_solve": None}
    assert rows(database)[0]["problem_to_solve"] is None


def test_the_length_limit_applies_after_trimming(client, database):
    add_profile()
    longest = "a" * MAX_PROBLEM_LENGTH

    assert client.put(URL, json={"problem_to_solve": f" {longest} "}).status_code == 200
    assert client.put(URL, json={"problem_to_solve": longest + "a"}).status_code == 422
    assert rows(database)[0]["problem_to_solve"] == longest


def test_an_empty_body_clears_nothing(client, database):
    add_profile()

    assert client.put(URL, json={}).status_code == 422
    assert rows(database)[0]["problem_to_solve"] == "Old answer"


def test_without_a_profile_nothing_is_created(client, database):
    assert client.get(URL).json() == {"problem_to_solve": None}

    response = client.put(URL, json={"problem_to_solve": "Clean water"})

    assert response.status_code == 404
    assert "finish onboarding" in response.json()["detail"]
    assert rows(database) == []


def test_sign_in_is_required(database):
    client = TestClient(app)

    assert client.get(URL).status_code == 401
    assert client.put(URL, json={"problem_to_solve": "Clean water"}).status_code == 401


def test_one_student_cannot_see_or_change_another(client, database):
    add_profile(user=OTHER, purpose="Theirs")

    assert client.get(URL).json() == {"problem_to_solve": None}
    body = {"problem_to_solve": "Mine", "user_id": OTHER}
    assert client.put(f"{URL}?user_id={OTHER}", json=body).status_code == 404
    assert rows(database)[0]["problem_to_solve"] == "Theirs"
