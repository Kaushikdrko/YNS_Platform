"""Sign-up codes: a wrong code and the OTP bypass.

The database, Firebase and the email sender are all faked.
"""

from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import admin_emails
from app.database import get_db
from app.main import app
from app.routers import auth_otp

LISTED_EMAIL = "klyne@yournextsteps.example"
STUDENT_EMAIL = "maya@example.org"


class FakeCodes:
    """Holds at most one code row, which is all these single-email tests need."""

    def __init__(self):
        self.row = None
        self.recent = 0

    def execute(self, _statement):
        pass

    def count(self):
        return self.recent

    def query(self, _model):
        return self

    def filter(self, *_conditions):
        return self

    def order_by(self, *_columns):
        return self

    def with_for_update(self):
        return self

    def first(self):
        return self.row

    def add(self, row):
        self.row = row

    def delete(self):
        self.row = None

    def commit(self):
        pass


@pytest.fixture
def signup(monkeypatch):
    """A client plus a record of the emails sent and the accounts created."""
    sent: dict[str, str] = {}
    created: list[str] = []
    verified: list[bool] = []
    codes = FakeCodes()
    statuses: list[int] = []

    def no_such_user(_email, **_kwargs):
        raise auth_otp.firebase_auth.UserNotFoundError("not found")

    def create_user(**kwargs):
        created.append(kwargs["email"])
        verified.append(kwargs["email_verified"])
        return SimpleNamespace(uid=kwargs["uid"])

    monkeypatch.setattr(admin_emails, "ADMIN_EMAILS", [" Klyne@YourNextSteps.Example "])
    monkeypatch.setattr(auth_otp, "get_firebase_app", lambda: None)
    monkeypatch.setattr(auth_otp.firebase_auth, "get_user_by_email", no_such_user)
    monkeypatch.setattr(auth_otp.firebase_auth, "create_user", create_user)
    monkeypatch.setattr(auth_otp.firebase_auth, "create_custom_token", lambda _uid, **_kwargs: b"token")
    monkeypatch.setattr(auth_otp, "send_otp_email", sent.__setitem__)
    app.dependency_overrides[get_db] = lambda: codes

    def set_bypass(enabled: bool):
        monkeypatch.setattr(
            auth_otp,
            "settings",
            replace(auth_otp.settings, otp_bypass=enabled, gcp_project_id="yns-interview-staging"),
        )

    set_bypass(False)
    client = TestClient(app)

    def post(path, body):
        response = client.post(path, json=body)
        statuses.append(response.status_code)
        return response.json()

    def start(email):
        return post("/api/auth/otp/start", {"email": email})

    def verify(email, code):
        body = {"email": email, "code": code, "password": "synthetic-password"}
        return post("/api/auth/otp/verify", body)

    yield SimpleNamespace(
        start=start,
        verify=verify,
        sent=sent,
        created=created,
        verified=verified,
        codes=codes,
        statuses=statuses,
        set_bypass=set_bypass,
    )
    app.dependency_overrides.clear()


def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


@pytest.mark.parametrize("email", [STUDENT_EMAIL, LISTED_EMAIL])
def test_a_wrong_code_never_creates_an_account(signup, email):
    assert signup.start(email)["success"]

    # One more try than the limit, so the locked-out path is covered too.
    for _ in range(auth_otp._MAX_ATTEMPTS + 1):
        assert not signup.verify(email, wrong(signup.sent[email]))["success"]

    assert signup.created == []


def test_the_correct_code_is_refused_once_the_attempts_run_out(signup):
    assert signup.start(STUDENT_EMAIL)["success"]
    code = signup.sent[STUDENT_EMAIL]

    for _ in range(auth_otp._MAX_ATTEMPTS):
        assert signup.verify(STUDENT_EMAIL, wrong(code))["error"] == "Incorrect code."

    for _ in range(2):
        assert signup.verify(STUDENT_EMAIL, code)["error"].startswith("Too many incorrect attempts")

    # The row stays, so asking for another code still has to wait out the cooldown.
    assert signup.codes.row is not None
    assert not signup.start(STUDENT_EMAIL)["success"]
    assert signup.created == []


@pytest.mark.parametrize("email", [STUDENT_EMAIL, LISTED_EMAIL])
@pytest.mark.parametrize("bypass", [False, True])
def test_no_code_is_issued_once_the_daily_limit_is_reached(signup, email, bypass):
    signup.set_bypass(bypass)
    signup.codes.recent = auth_otp._MAX_CODES_PER_WINDOW

    result = signup.start(email)

    assert not result["success"]
    assert result["error"].startswith("Too many codes requested")
    assert signup.codes.row is None
    assert signup.sent == {}


@pytest.mark.parametrize("bypass", [False, True])
def test_a_sign_up_with_a_real_code_is_verified(signup, bypass):
    # With the bypass on, only a listed email is sent a real code.
    email = LISTED_EMAIL if bypass else STUDENT_EMAIL
    signup.set_bypass(bypass)
    assert signup.start(email)["success"]

    assert signup.verify(email, signup.sent[email])["success"]
    assert signup.verified == [True]


@pytest.mark.parametrize("email", [LISTED_EMAIL, LISTED_EMAIL.upper()])
def test_the_bypass_never_works_for_a_listed_email(signup, email):
    signup.set_bypass(True)
    assert signup.start(email)["success"]
    code = signup.sent[LISTED_EMAIL]

    assert signup.verify(email, wrong(code)) == {"success": False, "custom_token": None, "error": "Incorrect code."}
    assert signup.created == []

    assert signup.verify(email, code)["success"]
    assert signup.created == [LISTED_EMAIL]


def test_the_bypass_still_accepts_any_code_for_an_unlisted_email(signup):
    signup.set_bypass(True)
    assert signup.start(STUDENT_EMAIL)["success"]
    assert signup.sent == {}

    assert signup.verify(STUDENT_EMAIL, "000000")["success"]
    assert signup.created == [STUDENT_EMAIL]
    assert signup.verified == [False]
