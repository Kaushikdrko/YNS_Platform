"""Onboarding and resume upload when storage, the database or the AI fails.

A fake session stands in for Postgres and records whether a transaction is open.
tests/integration/test_onboarding_resume.py covers the same against a database.
"""

import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.dependencies import get_current_claims
from app.main import app
from app.models import CareerProfile, Resume
from app.services import resume_upload

USER_ID = "22222222-2222-4222-8222-222222222222"
SECRET = "supabase said: bucket secret-detail"
PAYLOAD = {
    "name": "Maya",
    "user_type": "college",
    "career_profile": {"major": "Biology", "target_field": "Research"},
}


class FakeQuery:
    def filter(self, *_):
        return self

    order_by = filter

    def first(self):
        return None


class FakeSession:
    """Just enough of a Session. Any read or write opens a transaction."""

    def __init__(self):
        self.open = False
        self.pending = []
        self.committed = []
        self.fail_on = None
        # Uses of the hourly resume limit, which is the only statement run directly.
        self.uses = 0

    def get(self, *_):
        self.open = True

    def query(self, *_):
        self.open = True
        return FakeQuery()

    def execute(self, *_):
        self.open = True
        self.uses += 1
        return SimpleNamespace(scalar_one=lambda: self.uses)

    def add(self, row):
        self.open = True
        self.pending.append(row)

    def flush(self):
        for row in self.pending:
            if isinstance(row, self.fail_on or ()):
                raise RuntimeError(SECRET)
            row.id = row.id or str(uuid.uuid4())

    def expunge(self, _row):
        pass

    def commit(self):
        self.committed += self.pending
        self.pending, self.open = [], False

    def rollback(self):
        self.pending, self.open = [], False


@pytest.fixture
def db():
    session = FakeSession()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_claims] = lambda: {
        "sub": USER_ID,
        "email": "maya@example.org",
    }
    yield session
    app.dependency_overrides.clear()


@pytest.fixture
def storage(db, monkeypatch):
    """In-memory storage and parser that must not run inside a transaction."""
    files = {}
    # Collected, not asserted in place: the upload code catches exceptions.
    inside_transaction = []

    def check(step):
        if db.open:
            inside_transaction.append(step)

    def save(path, content, _mime_type):
        check("upload")
        files[path] = content

    def read(path):
        check("download")
        return files[path]

    class Facts:
        def model_dump_json(self):
            return "{}"

    def parse(_content):
        check("AI call")
        return Facts()

    monkeypatch.setattr(resume_upload, "save_resume", save)
    monkeypatch.setattr(resume_upload, "read_resume", read)
    monkeypatch.setattr(resume_upload, "delete_resume", files.pop)
    monkeypatch.setattr(resume_upload, "parse_resume_pdf", parse)
    monkeypatch.setattr(resume_upload, "write_resume_extracted_text", lambda *_: None)
    yield files
    assert inside_transaction == []


def submit(payload=None, content=b"%PDF-1.4"):
    return TestClient(app).post(
        "/api/onboarding/submit",
        data={"payload": payload or json.dumps(PAYLOAD)},
        files={"resume_file": ("cv.pdf", content, "application/pdf")},
    ).json()


def upload(content=b"%PDF-1.4"):
    return TestClient(app).post(
        "/api/resumes", files={"file": ("cv.pdf", content, "application/pdf")}
    ).json()


def resumes(db):
    return [row for row in db.committed if isinstance(row, Resume)]


def fail(*_):
    raise RuntimeError(SECRET)


def test_a_resume_is_saved_after_the_profile(db, storage):
    assert submit() == {"success": True, "error": None, "warning": None}
    assert len(resumes(db)) == 1
    assert len(storage) == 1


def test_a_failed_upload_keeps_the_profile_and_warns(db, storage, monkeypatch):
    monkeypatch.setattr(resume_upload, "save_resume", fail)

    result = submit()

    assert result["success"] is True
    assert "couldn't save your resume" in result["warning"]
    assert SECRET not in json.dumps(result)
    assert db.committed, "the profile was not committed"
    assert not resumes(db)


def test_a_failed_resume_row_removes_the_file(db, storage):
    db.fail_on = Resume

    result = submit()

    assert result["success"] is True
    assert result["warning"]
    assert db.committed and not resumes(db)
    assert storage == {}


def test_a_failed_resume_commit_keeps_the_file(db, storage, monkeypatch):
    # The server may have committed before the connection dropped.
    commit = db.commit

    def fail_on_the_resume():
        # Not the commit before it, which counts the upload.
        if db.pending:
            fail()
        commit()

    monkeypatch.setattr(db, "commit", fail_on_the_resume)

    result = upload()

    assert result["success"] is False
    assert len(storage) == 1
    assert not db.open


def test_a_failed_analysis_still_saves_without_a_raw_error(db, storage, monkeypatch):
    monkeypatch.setattr(resume_upload, "parse_resume_pdf", fail)

    result = upload()

    assert result["success"] is True
    assert result["parse_status"] == "failed"
    assert SECRET not in json.dumps(result)


def test_a_failed_profile_save_has_a_fixed_message(db, storage, monkeypatch):
    monkeypatch.setattr(db, "commit", fail)

    result = submit()

    assert result["success"] is False
    assert result["error"] == "We couldn't save your profile. Please try again."
    assert storage == {}


def test_an_unreadable_payload_is_not_echoed(db, storage):
    result = submit(json.dumps({"name": "private-name"}))

    assert result["success"] is False
    assert "private-name" not in result["error"]
    assert "pydantic" not in result["error"]


def test_a_failed_resume_upload_has_a_fixed_message(db, storage, monkeypatch, caplog):
    monkeypatch.setattr(resume_upload, "save_resume", fail)

    result = upload()

    assert result["success"] is False
    assert result["error"] == "We couldn't save your resume. Please try again."
    assert any(record.message == "resume_upload_failed" for record in caplog.records)


TOO_LARGE = b"x" * (resume_upload.MAX_RESUME_BYTES + 1)


def test_an_oversized_resume_keeps_the_profile_and_warns(db, storage):
    purpose = "Improve park access."
    result = submit(json.dumps({**PAYLOAD, "problem_to_solve": purpose}), content=TOO_LARGE)

    assert result["success"] is True
    assert "larger than 5 MB" in result["warning"]
    profile = saved_profile(db)
    assert profile.user_id == USER_ID
    assert profile.major == PAYLOAD["career_profile"]["major"]
    assert profile.target_field == PAYLOAD["career_profile"]["target_field"]
    assert profile.problem_to_solve == purpose
    assert not resumes(db)
    assert storage == {}


def test_the_upload_route_refuses_an_oversized_resume(db, storage):
    result = upload(TOO_LARGE)

    assert result["success"] is False
    assert result["error"] == "Resume must be 5 MB or smaller."
    assert storage == {} and not resumes(db)


def test_a_resume_of_exactly_the_limit_is_saved(db, storage):
    assert upload(TOO_LARGE[:-1])["success"] is True
    assert len(resumes(db)) == 1


def test_reading_stops_once_the_limit_is_passed():
    class Endless:
        read_bytes = 0

        def read(self, size):
            self.read_bytes += size
            return b"x" * size

    file = Endless()
    with pytest.raises(resume_upload.ResumeTooLarge):
        resume_upload.read_upload(file)

    assert file.read_bytes <= resume_upload.MAX_RESUME_BYTES + 64 * 1024


def saved_profile(db):
    return next(row for row in db.committed if isinstance(row, CareerProfile))


def test_the_problem_to_solve_is_saved(db, storage):
    assert submit(json.dumps({**PAYLOAD, "problem_to_solve": "  Cleaner water.  "}))["success"]

    assert saved_profile(db).problem_to_solve == "Cleaner water."


@pytest.mark.parametrize("payload", [PAYLOAD, {**PAYLOAD, "problem_to_solve": " "}])
def test_resubmitting_without_an_answer_keeps_the_old_one(db, storage, monkeypatch, payload):
    existing = CareerProfile(id="p1", user_id=USER_ID, problem_to_solve="Cleaner water.")

    class Found(FakeQuery):
        def first(self):
            return existing

    real_query = db.query
    monkeypatch.setattr(
        db, "query", lambda model: Found() if model is CareerProfile else real_query(model)
    )

    assert submit(json.dumps(payload))["success"]

    assert existing.problem_to_solve == "Cleaner water."


def test_an_overlong_problem_is_refused(db, storage):
    result = submit(json.dumps({**PAYLOAD, "problem_to_solve": "x" * 501}))

    assert result["success"] is False
    assert not db.committed


def test_the_problem_is_trimmed_before_checking_the_limit(db, storage):
    purpose = "x" * 500
    payload = {**PAYLOAD, "problem_to_solve": f"  {purpose}\n"}

    assert submit(json.dumps(payload))["success"] is True
    assert saved_profile(db).problem_to_solve == purpose


def test_over_the_limit_onboarding_keeps_the_profile_and_skips_the_analysis(
    db, storage, monkeypatch
):
    analyzed = []
    monkeypatch.setattr(resume_upload, "parse_resume_pdf", analyzed.append)
    db.uses = 10

    result = submit(json.dumps({**PAYLOAD, "problem_to_solve": "Cleaner water."}))

    assert result["success"] is True
    assert "hourly limit" in result["warning"]
    assert saved_profile(db).problem_to_solve == "Cleaner water."
    assert len(resumes(db)) == 1 and len(storage) == 1
    assert analyzed == []


def test_over_the_limit_the_upload_route_refuses(db, storage):
    db.uses = 10

    response = TestClient(app).post(
        "/api/resumes", files={"file": ("cv.pdf", b"%PDF-1.4", "application/pdf")}
    )

    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert int(response.headers["Retry-After"]) >= 1
    assert storage == {} and not resumes(db)


@pytest.mark.parametrize("step", ["execute", "commit"])
def test_a_failed_count_keeps_the_profile_and_starts_no_analysis(db, storage, monkeypatch, step):
    analyzed = []
    monkeypatch.setattr(resume_upload, "parse_resume_pdf", analyzed.append)
    real = getattr(db, step)

    def broken(*args):
        # The profile's own commit comes first and must succeed.
        if step == "execute" or db.uses:
            raise OperationalError("count", {}, Exception(SECRET))
        real(*args)

    monkeypatch.setattr(db, step, broken)

    result = submit(json.dumps({**PAYLOAD, "problem_to_solve": "Cleaner water."}))

    assert result["success"] is True
    assert "couldn't save your resume" in result["warning"]
    assert SECRET not in json.dumps(result)
    assert saved_profile(db).problem_to_solve == "Cleaner water."
    assert analyzed == [] and not resumes(db) and storage == {}
