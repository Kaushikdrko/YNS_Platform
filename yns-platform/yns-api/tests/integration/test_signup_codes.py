"""Sign-up codes against a real PostgreSQL, where row locks actually apply.

Firebase and the email sender are faked.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from itertools import count
from threading import Barrier
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models import SignupOtpCode
from app.routers import auth_otp
from app.schemas.auth_otp import OtpStartRequest, OtpVerifyRequest

pytestmark = pytest.mark.database

FIRST_EMAIL = "maya@example.org"
SECOND_EMAIL = "noah@example.org"
GUESSES_AT_ONCE = 20
# Written out, so that raising the limit in the code fails here.
MAX_GUESSES = 5
LOCK_NOT_AVAILABLE = "55P03"


@pytest.fixture
def signup(database, monkeypatch):
    sent: dict[str, str] = {}
    created: list[str] = []
    codes = count(111111, 111111)  # distinct and predictable

    def no_such_user(_email, **_kwargs):
        raise auth_otp.firebase_auth.UserNotFoundError("not found")

    def create_user(**kwargs):
        created.append(kwargs["email"])
        return SimpleNamespace(uid=kwargs["uid"])

    monkeypatch.setattr(auth_otp, "settings", replace(auth_otp.settings, otp_bypass=False))
    monkeypatch.setattr(auth_otp, "get_firebase_app", lambda: None)
    monkeypatch.setattr(auth_otp.firebase_auth, "get_user_by_email", no_such_user)
    monkeypatch.setattr(auth_otp.firebase_auth, "create_user", create_user)
    monkeypatch.setattr(auth_otp.firebase_auth, "create_custom_token", lambda _uid, **_kwargs: b"token")
    monkeypatch.setattr(auth_otp, "send_otp_email", sent.__setitem__)
    monkeypatch.setattr(auth_otp.secrets, "randbelow", lambda _limit: next(codes))

    def start(email):
        with Session(database) as db:
            return auth_otp.start_otp(OtpStartRequest(email=email), db)

    def verify(email, code):
        body = OtpVerifyRequest(email=email, code=code, password="synthetic-password")
        with Session(database) as db:
            return auth_otp.verify_otp(body, db)

    def attempts(email):
        with Session(database) as db:
            return db.scalar(select(SignupOtpCode.attempts).where(SignupOtpCode.email == email))

    return SimpleNamespace(start=start, verify=verify, attempts=attempts, sent=sent, created=created)


def test_wrong_codes_sent_at_once_get_no_more_than_five_guesses(signup, monkeypatch):
    assert signup.start(FIRST_EMAIL).success
    code = signup.sent[FIRST_EMAIL]

    # Hashing happens between reading the attempt count and writing it, so a
    # pause here lets the requests overlap if nothing makes them take turns.
    hash_code = auth_otp._hash_code

    def slow_hash(value):
        time.sleep(0.05)
        return hash_code(value)

    monkeypatch.setattr(auth_otp, "_hash_code", slow_hash)
    together = Barrier(GUESSES_AT_ONCE)

    def guess(number):
        together.wait(timeout=10)
        return signup.verify(FIRST_EMAIL, f"{number:06d}").error

    with ThreadPoolExecutor(GUESSES_AT_ONCE) as pool:
        errors = list(pool.map(guess, range(GUESSES_AT_ONCE)))

    checked = errors.count("Incorrect code.")
    refused = sum(error.startswith("Too many incorrect attempts") for error in errors)
    assert checked == MAX_GUESSES
    assert refused == GUESSES_AT_ONCE - MAX_GUESSES
    assert signup.attempts(FIRST_EMAIL) == MAX_GUESSES

    assert not signup.verify(FIRST_EMAIL, code).success
    assert signup.created == []


def test_the_code_row_stays_locked_while_a_guess_is_checked(signup, database, monkeypatch):
    assert signup.start(FIRST_EMAIL).success
    hash_code = auth_otp._hash_code
    refusals = []

    def try_to_lock_then_hash(value):
        # verify has read the row and not yet written it.
        same_row = select(SignupOtpCode.id).where(SignupOtpCode.email == FIRST_EMAIL)
        with database.connect() as other:
            try:
                other.execute(same_row.with_for_update(nowait=True))
                refusals.append(None)
            except OperationalError as error:
                refusals.append(error.orig.pgcode)
        return hash_code(value)

    monkeypatch.setattr(auth_otp, "_hash_code", try_to_lock_then_hash)

    assert signup.verify(FIRST_EMAIL, "000000").error == "Incorrect code."
    assert refusals == [LOCK_NOT_AVAILABLE]


def test_a_code_issued_for_one_address_fails_for_another(signup):
    assert signup.start(FIRST_EMAIL).success
    first_code = signup.sent[FIRST_EMAIL]

    # An address that never asked for a code.
    assert not signup.verify(SECOND_EMAIL, first_code).success

    # An address with its own code waiting.
    assert signup.start(SECOND_EMAIL).success
    assert signup.sent[SECOND_EMAIL] != first_code
    assert signup.verify(SECOND_EMAIL, first_code).error == "Incorrect code."
    assert signup.created == []

    assert signup.verify(FIRST_EMAIL, first_code).success
    assert signup.created == [FIRST_EMAIL]
