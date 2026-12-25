from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.dependencies import get_current_student
from app.main import app
from app.models import CareerProfile


@pytest.mark.parametrize(
    "interview_type", ["college_admissions", "honors_program", "general_practice", "custom"]
)
def test_profile_endpoint_returns_stored_interview_type(monkeypatch, interview_type):
    profile = CareerProfile(
        id="profile", user_id="student", grade_level="12", interview_type=interview_type,
    )
    db = Mock()
    query = db.query.return_value
    query.filter.return_value = query
    query.order_by.return_value = query
    query.first.return_value = profile
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db)
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: "student")

    response = TestClient(app).get("/api/high-school-profiles/user/student")

    assert response.status_code == 200
    assert response.json()["interview_type"] == interview_type
