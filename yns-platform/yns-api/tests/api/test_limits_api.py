"""The replies for a used-up limit and for a busy AI, and the per-student counts.

SQLite here; simultaneous counting is in tests/integration/test_rate_limits.py.
"""

import threading
import uuid
from dataclasses import replace

import pytest
from google.genai.errors import APIError

from app.api.resume import router as resume
from app.core.schemas.student import ResumeFacts
from app.database import SessionLocal
from app.dependencies import get_current_student
from app.main import app
from app.services import gemini_client, job_posting_import, rate_limits
from app.services.ai_errors import AIBusyError
from tests.api.conftest import STUDENT

IMPORT = "/api/job-postings/import"
LINK = {"url": "https://example.org/job"}

pytestmark = pytest.mark.usefixtures("database")


@pytest.fixture
def limits(monkeypatch):
    monkeypatch.setattr(rate_limits, "settings", replace(
        rate_limits.settings, job_import_hourly_limit=2, resume_hourly_limit=2,
    ))


@pytest.fixture
def now(monkeypatch):
    clock = [7200.0]
    monkeypatch.setattr(rate_limits.time, "time", lambda: clock[0])
    return clock


@pytest.fixture
def imported(monkeypatch):
    """``error`` is raised by the import; ``calls`` counts them."""
    state = {"calls": 0, "error": None}

    def import_posting(url):
        state["calls"] += 1
        if state["error"]:
            raise state["error"]
        return job_posting_import.ImportedPosting(job_description="d", posting_url=url)

    monkeypatch.setattr(job_posting_import, "import_posting", import_posting)
    return state


def test_a_used_up_limit_is_a_429_until_the_next_window(client, limits, now, imported):
    assert [client.post(IMPORT, json=LINK).status_code for _ in range(2)] == [200, 200]
    now[0] += 600.5
    response = client.post(IMPORT, json=LINK)

    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert isinstance(response.json()["detail"], str)
    assert response.headers["Retry-After"] == "3000"
    assert imported["calls"] == 2

    now[0] += 3000
    assert client.post(IMPORT, json=LINK).status_code == 200


def test_a_failed_import_still_counts(client, limits, now, imported):
    imported["error"] = ValueError("Unreadable.")
    assert [client.post(IMPORT, json=LINK).status_code for _ in range(3)] == [400, 400, 429]


def test_one_students_limit_leaves_the_others_and_other_actions(
    client, limits, now, imported, monkeypatch
):
    for _ in range(3):
        client.post(IMPORT, json=LINK)
    with SessionLocal() as db:
        rate_limits.use(db, STUDENT, rate_limits.RESUME)

    other = str(uuid.uuid4())
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: other)
    assert client.post(IMPORT, json=LINK).status_code == 200


def test_resume_parsing_is_limited(client, limits, now, monkeypatch):
    pdf = {"id": "r1", "file_name": "r.pdf", "mime_type": "application/pdf"}
    monkeypatch.setattr(resume, "download_resume_bytes", lambda *_: (pdf, b"%PDF"))
    monkeypatch.setattr(resume, "parse_resume_pdf", lambda _: ResumeFacts(raw_text="r"))
    monkeypatch.setattr(resume, "write_resume_extracted_text", lambda *_: None)

    statuses = [client.post("/api/resume/parse").status_code for _ in range(3)]

    assert statuses == [200, 200, 429]


@pytest.mark.parametrize("error, status, code", [
    (AIBusyError(), 503, "ai_busy"),
    (APIError(429, {"error": {"message": "quota"}}), 503, "ai_busy"),
    (APIError(500, {"error": {"message": "down"}}), 502, None),
])
def test_a_busy_ai_is_a_503_with_a_wait(client, limits, now, imported, monkeypatch, error, status, code):
    imported["error"] = error
    response = client.post(IMPORT, json=LINK)

    assert response.status_code == status
    assert response.json().get("code") == code
    assert response.headers.get("Retry-After") == ("10" if code else None)

    # The same through a route with no handling of its own.
    def parse(_bytes):
        raise error

    pdf = {"id": "r1", "file_name": "r.pdf", "mime_type": "application/pdf"}
    monkeypatch.setattr(resume, "download_resume_bytes", lambda *_: (pdf, b"%PDF"))
    monkeypatch.setattr(resume, "parse_resume_pdf", parse)
    response = client.post("/api/resume/parse")

    assert response.status_code == status
    assert response.json().get("code") == code


def test_the_browser_may_read_retry_after(client, limits, now, imported):
    imported["error"] = AIBusyError()
    response = client.post(IMPORT, json=LINK, headers={"Origin": "http://localhost:3000"})

    assert "Retry-After" in response.headers["access-control-expose-headers"]


def test_a_busy_interviewer_moves_on(client, session_id, ai, monkeypatch):
    turns = f"/api/sessions/{session_id}/turns"
    saved = client.post(turns, json={"turn_index": 0, "answer_text": "a", "base_version": 0})
    assert saved.status_code == 200
    places = threading.BoundedSemaphore(1)
    places.acquire()
    monkeypatch.setattr(gemini_client, "_places", places)
    monkeypatch.setattr(gemini_client, "PLACE_WAIT_SECONDS", 0.01)

    response = client.post(f"{turns}/0/follow-up", json={"answer_version": 1})

    assert response.status_code == 200
    assert response.json()["turn"]["follow_up"] is None
    assert ai.asked == []
