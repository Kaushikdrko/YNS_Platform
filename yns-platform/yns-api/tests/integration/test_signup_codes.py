"""Sign-up codes against a real PostgreSQL, where row locks actually apply.

Firebase and the email sender are faked.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from itertools import count
from threading import Barrier, Lock
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models import SignupOtpCode
from app.routers import auth_otp
from app.schemas.auth_otp import OtpStartRequest, OtpVerifyRequest

pytestmark = pytest.mark.database

FIRST_EMAIL = "maya@example.org"
SECOND_EMAIL = "noah@example.org"
GUESSES_AT_ONCE = 20
STARTS_AT_ONCE = 20
# Written out, so that raising the limit in the code fails here.
MAX_GUESSES = 5
MAX_CODES_A_DAY = 10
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

    def rows(email):
        with Session(database) as db:
            return db.scalar(select(func.count()).where(SignupOtpCode.email == email))

    def age(email, by):
        with Session(database) as db:
            db.execute(
                update(SignupOtpCode)
                .where(SignupOtpCode.email == email)
                .values(created_at=SignupOtpCode.created_at - by)
            )
            db.commit()

    return SimpleNamespace(
        start=start,
        verify=verify,
        attempts=attempts,
        rows=rows,
        age=age,
        sent=sent,
        created=created,
    )


@pytest.fixture
def no_cooldown(monkeypatch):
    monkeypatch.setattr(auth_otp, "_RESEND_COOLDOWN", timedelta(0))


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


def test_starts_sent_at_once_store_and_send_one_code(signup, monkeypatch):
    emails = []
    monkeypatch.setattr(auth_otp, "send_otp_email", lambda email, _code: emails.append(email))

    # Hashing happens between the checks and the insert, so a pause here lets
    # the requests overlap if nothing makes them take turns.
    hash_code = auth_otp._hash_code

    def slow_hash(value):
        time.sleep(0.05)
        return hash_code(value)

    monkeypatch.setattr(auth_otp, "_hash_code", slow_hash)
    together = Barrier(STARTS_AT_ONCE)

    def start(_number):
        together.wait(timeout=10)
        return signup.start(FIRST_EMAIL).success

    with ThreadPoolExecutor(STARTS_AT_ONCE) as pool:
        results = list(pool.map(start, range(STARTS_AT_ONCE)))

    assert results.count(True) == 1
    assert signup.rows(FIRST_EMAIL) == 1
    assert emails == [FIRST_EMAIL]


def test_start_holds_the_lock_for_its_address_only(signup, database, monkeypatch):
    hash_code = auth_otp._hash_code
    got_lock = []

    def try_the_locks_then_hash(value):
        # start has passed its checks and not yet inserted the row.
        with database.connect() as other:
            for email in (FIRST_EMAIL, SECOND_EMAIL):
                attempt = select(func.pg_try_advisory_xact_lock(func.hashtext(email)))
                got_lock.append(other.scalar(attempt))
        return hash_code(value)

    monkeypatch.setattr(auth_otp, "_hash_code", try_the_locks_then_hash)

    assert signup.start(FIRST_EMAIL).success
    assert got_lock == [False, True]


def test_the_eleventh_code_in_a_day_is_refused(signup, no_cooldown):
    for _ in range(MAX_CODES_A_DAY):
        assert signup.start(FIRST_EMAIL).success
    signup.sent.clear()
    # Still inside the window.
    signup.age(FIRST_EMAIL, timedelta(hours=23))

    refused = signup.start(FIRST_EMAIL)

    assert not refused.success
    assert refused.error.startswith("Too many codes requested")
    assert signup.sent == {}
    assert signup.rows(FIRST_EMAIL) == MAX_CODES_A_DAY

    # The limit is per address.
    assert signup.start(SECOND_EMAIL).success


def test_codes_older_than_a_day_do_not_count_and_are_deleted(signup, no_cooldown):
    for _ in range(MAX_CODES_A_DAY):
        assert signup.start(FIRST_EMAIL).success
    assert signup.start(SECOND_EMAIL).success
    signup.age(FIRST_EMAIL, timedelta(hours=25))
    signup.age(SECOND_EMAIL, timedelta(hours=25))

    assert signup.start(FIRST_EMAIL).success

    assert signup.rows(FIRST_EMAIL) == 1
    # Another address's old row is not this request's to delete.
    assert signup.rows(SECOND_EMAIL) == 1


def test_an_older_unexpired_code_is_refused_once_a_newer_one_exists(signup, no_cooldown):
    assert signup.start(FIRST_EMAIL).success
    older = signup.sent[FIRST_EMAIL]
    assert signup.start(FIRST_EMAIL).success
    assert signup.sent[FIRST_EMAIL] != older

    assert signup.verify(FIRST_EMAIL, older).error == "Incorrect code."
    assert signup.created == []


def test_success_deletes_every_code_for_that_address_only(signup, no_cooldown):
    assert signup.start(FIRST_EMAIL).success
    assert signup.start(FIRST_EMAIL).success
    assert signup.start(SECOND_EMAIL).success

    assert signup.verify(FIRST_EMAIL, signup.sent[FIRST_EMAIL]).success

    assert signup.rows(FIRST_EMAIL) == 0
    assert signup.rows(SECOND_EMAIL) == 1


def test_two_right_codes_sent_at_once_make_one_account(signup, monkeypatch):
    assert signup.start(FIRST_EMAIL).success
    code = signup.sent[FIRST_EMAIL]
    both = Barrier(2)
    first = Lock()

    def create_user(**kwargs):
        both.wait(timeout=10)  # neither has deleted the code yet
        if first.acquire(blocking=False):
            return SimpleNamespace(uid=kwargs["uid"])
        raise auth_otp.firebase_auth.EmailAlreadyExistsError("exists", cause=None, http_response=None)

    monkeypatch.setattr(auth_otp.firebase_auth, "create_user", create_user)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: signup.verify(FIRST_EMAIL, code), range(2)))

    assert sorted(result.success for result in results) == [False, True]
    assert signup.rows(FIRST_EMAIL) == 0
