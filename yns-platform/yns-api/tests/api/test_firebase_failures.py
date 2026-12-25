"""Firebase being unreachable or refusing us, at sign-in and sign-up.

Firebase, the database and the email sender are all faked.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from firebase_admin import auth as firebase_auth
from firebase_admin import exceptions
from google.auth.exceptions import DefaultCredentialsError, RefreshError, TransportError

from app.log_config import JsonFormatter
from app.main import app
from app.middleware import auth
from app.routers import auth_otp

# Shared fixture: fake codes, accounts and email.
from tests.api.test_otp_signup_api import STUDENT_EMAIL, signup  # noqa: F401

SECRET = "synthetic-secret-detail"

FAILURES = [
    exceptions.PermissionDeniedError(SECRET),
    exceptions.UnavailableError(SECRET),
    exceptions.DeadlineExceededError(SECRET),
    firebase_auth.InsufficientPermissionError(SECRET, cause=None, http_response=None),
    firebase_auth.UnexpectedResponseError(SECRET),
    firebase_auth.CertificateFetchError(SECRET, cause=None),
    DefaultCredentialsError(SECRET),
    RefreshError(SECRET),
    TransportError(SECRET),
]
REFUSALS = [
    firebase_auth.InvalidIdTokenError(SECRET),
    firebase_auth.ExpiredIdTokenError(SECRET, cause=None),
    firebase_auth.RevokedIdTokenError(SECRET),
    firebase_auth.UserDisabledError(SECRET),
    firebase_auth.UserNotFoundError(SECRET),
    ValueError(SECRET),
]


def raising(error):
    def fail(*_args, **_kwargs):
        raise error

    return fail


def sign_in(monkeypatch, error):
    monkeypatch.setattr(auth, "get_firebase_app", lambda: None)
    monkeypatch.setattr(auth.firebase_auth, "verify_id_token", raising(error))
    return TestClient(app).get(
        "/api/sessions/unfinished", headers={"Authorization": "Bearer synthetic"}
    )


@pytest.mark.parametrize("error", FAILURES, ids=lambda e: type(e).__name__)
def test_a_firebase_failure_at_sign_in_is_a_502(monkeypatch, error):
    response = sign_in(monkeypatch, error)
    assert response.status_code == 502
    assert response.json()["detail"] == auth.UNAVAILABLE_MESSAGE
    assert SECRET not in response.text


@pytest.mark.parametrize("error", REFUSALS, ids=lambda e: type(e).__name__)
def test_a_refused_token_is_still_a_401(monkeypatch, error):
    response = sign_in(monkeypatch, error)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired token"


@pytest.mark.parametrize("call", ["get_user_by_email", "create_user", "create_custom_token"])
@pytest.mark.parametrize("error", FAILURES, ids=lambda e: type(e).__name__)
def test_a_firebase_failure_at_sign_up_is_a_502(signup, monkeypatch, call, error):  # noqa: F811
    monkeypatch.setattr(auth_otp.firebase_auth, call, raising(error))

    body = signup.start(STUDENT_EMAIL)
    if call != "get_user_by_email":
        body = signup.verify(STUDENT_EMAIL, signup.sent[STUDENT_EMAIL])

    assert signup.statuses[-1] == 502
    assert body["detail"] == auth.UNAVAILABLE_MESSAGE
    assert "custom_token" not in body and SECRET not in str(body)
    assert signup.created == []


@pytest.mark.parametrize("call", ["create_custom_token", "create_user"])
def test_the_code_still_works_after_a_firebase_failure(signup, monkeypatch, call):  # noqa: F811
    signup.start(STUDENT_EMAIL)
    code = signup.sent[STUDENT_EMAIL]
    with monkeypatch.context() as broken:
        broken.setattr(auth_otp.firebase_auth, call, raising(exceptions.UnavailableError(SECRET)))
        signup.verify(STUDENT_EMAIL, code)
    assert signup.statuses[-1] == 502

    assert signup.verify(STUDENT_EMAIL, code)["success"] is True
    assert signup.created == [STUDENT_EMAIL]
    assert signup.codes.row is None


def test_an_account_made_by_another_request_is_reported(signup, monkeypatch):  # noqa: F811
    signup.start(STUDENT_EMAIL)
    monkeypatch.setattr(
        auth_otp.firebase_auth,
        "create_user",
        raising(firebase_auth.EmailAlreadyExistsError(SECRET, cause=None, http_response=None)),
    )

    body = signup.verify(STUDENT_EMAIL, signup.sent[STUDENT_EMAIL])

    assert body == {"success": False, "custom_token": None, "error": "An account with this email already exists."}


def test_first_requests_at_once_initialize_firebase_once(monkeypatch):
    started = []

    def initialize_app(*_args):
        started.append(1)
        time.sleep(0.05)
        return object()

    monkeypatch.setattr(auth, "_firebase_app", None)
    monkeypatch.setattr(auth.credentials, "ApplicationDefault", lambda: None)
    monkeypatch.setattr(auth.firebase_admin, "initialize_app", initialize_app)

    with ThreadPoolExecutor(8) as pool:
        apps = list(pool.map(lambda _: auth.get_firebase_app(), range(8)))

    assert len(started) == 1 and len(set(map(id, apps))) == 1


def test_a_token_that_cannot_be_signed_is_a_502(signup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(auth_otp.firebase_auth, "create_custom_token", raising(ValueError(SECRET)))
    signup.start(STUDENT_EMAIL)

    body = signup.verify(STUDENT_EMAIL, signup.sent[STUDENT_EMAIL])

    assert signup.statuses[-1] == 502
    assert body["detail"] == auth.UNAVAILABLE_MESSAGE
    assert signup.created == []


def test_a_failed_code_email_gives_a_fixed_message_and_logs_only_the_type(
    signup, monkeypatch, caplog  # noqa: F811
):
    monkeypatch.setattr(
        auth_otp, "send_otp_email", raising(RuntimeError(f"{SECRET} {STUDENT_EMAIL}"))
    )

    with caplog.at_level(logging.ERROR, logger="app"):
        body = signup.start(STUDENT_EMAIL)

    assert body["success"] is False
    assert body["error"].startswith("We couldn't send the verification email.")
    assert SECRET not in body["error"]
    [record] = [r for r in caplog.records if r.getMessage() == "otp_email_failed"]
    logged = JsonFormatter().format(record)
    assert "RuntimeError" in logged
    assert SECRET not in logged and STUDENT_EMAIL not in logged
