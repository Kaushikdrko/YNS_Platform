"""A failed resume upload must not undo the onboarding profile, on real Postgres."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import get_db
from app.dependencies import get_current_claims
from app.main import app
from app.models import AppUser, CareerProfile, Resume
from app.services import resume_upload

pytestmark = pytest.mark.database

USER_ID = "22222222-2222-4222-8222-222222222222"


def test_the_profile_survives_a_failed_upload(database, monkeypatch):
    sessions = sessionmaker(bind=database, autoflush=False)

    def session():
        with sessions() as db:
            yield db

    # What another connection can see at the moment storage is called.
    completed_when_uploading = []

    def fail(*_):
        with sessions() as other:
            user = other.get(AppUser, USER_ID)
            completed_when_uploading.append(user is not None and user.onboarding_completed)
        raise RuntimeError("storage is down")

    monkeypatch.setattr(resume_upload, "save_resume", fail)
    app.dependency_overrides[get_db] = session
    app.dependency_overrides[get_current_claims] = lambda: {
        "sub": USER_ID,
        "email": "maya@example.org",
    }
    try:
        response = TestClient(app).post(
            "/api/onboarding/submit",
            data={"payload": json.dumps({"name": "Maya", "user_type": "college"})},
            files={"resume_file": ("cv.pdf", b"%PDF-1.4", "application/pdf")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.json()["success"] is True
    assert response.json()["warning"]
    assert completed_when_uploading == [True]
    with sessions() as db:
        assert db.get(AppUser, USER_ID).onboarding_completed is True
        assert db.query(CareerProfile).count() == 1
        assert db.query(Resume).count() == 0
