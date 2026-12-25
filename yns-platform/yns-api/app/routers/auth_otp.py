import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from firebase_admin import auth as firebase_auth
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.admin_emails import is_admin_email
from app.database import get_db
from app.middleware.auth import firebase_call, get_firebase_app
from app.models import SignupOtpCode
from app.schemas.auth_otp import (
    OtpStartRequest,
    OtpStartResponse,
    OtpVerifyRequest,
    OtpVerifyResponse,
)
from app.config import settings
from app.services.otp_email import send_otp_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/otp", tags=["auth"])

_CODE_TTL = timedelta(minutes=10)
_RESEND_COOLDOWN = timedelta(seconds=30)
_MAX_ATTEMPTS = 5
# Caps guessing across codes: each new code brings _MAX_ATTEMPTS more tries.
_MAX_CODES_PER_WINDOW = 10
_CODE_WINDOW = timedelta(hours=24)


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _bypass_applies(email: str) -> bool:
    """The bypass never covers a listed email: verifying it grants Champion access."""
    return settings.otp_bypass and not is_admin_email(email)


@router.post("/start", response_model=OtpStartResponse)
def start_otp(body: OtpStartRequest, db: Session = Depends(get_db)) -> OtpStartResponse:
    email = body.email.lower()

    with firebase_call():
        try:
            firebase_auth.get_user_by_email(email, app=get_firebase_app())
            return OtpStartResponse(success=False, error="An account with this email already exists.")
        except firebase_auth.UserNotFoundError:
            pass

    # Requests for one address take turns until commit (or the session closes),
    # so parallel ones can't all pass the checks below.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(email))))

    # Read after the lock: a request that waited must not use an old time.
    now = datetime.now(timezone.utc)
    existing = (
        db.query(SignupOtpCode)
        .filter(SignupOtpCode.email == email)
        .order_by(SignupOtpCode.created_at.desc())
        .first()
    )
    if existing and (now - existing.created_at) < _RESEND_COOLDOWN:
        return OtpStartResponse(success=False, error="Please wait a moment before requesting another code.")

    window_start = now - _CODE_WINDOW
    recent = (
        db.query(SignupOtpCode)
        .filter(SignupOtpCode.email == email, SignupOtpCode.created_at > window_start)
        .count()
    )
    if recent >= _MAX_CODES_PER_WINDOW:
        return OtpStartResponse(
            success=False, error="Too many codes requested for this email. Please try again later."
        )

    # Rows inside the window are what the count above reads, so only older ones go.
    db.query(SignupOtpCode).filter(
        SignupOtpCode.email == email, SignupOtpCode.created_at <= window_start
    ).delete()

    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        SignupOtpCode(
            email=email,
            code_hash=_hash_code(code),
            attempts=0,
            expires_at=now + _CODE_TTL,
            created_at=now,
        )
    )
    db.commit()

    if not _bypass_applies(email):
        try:
            send_otp_email(email, code)
        except Exception as exc:
            # The type only: a provider's message can quote the address.
            logger.error("otp_email_failed", exc_info=exc)
            return OtpStartResponse(
                success=False,
                error="We couldn't send the verification email. Please wait a moment and try again.",
            )

    return OtpStartResponse(success=True)


@router.post("/verify", response_model=OtpVerifyResponse)
def verify_otp(body: OtpVerifyRequest, db: Session = Depends(get_db)) -> OtpVerifyResponse:
    email = body.email.lower()
    now = datetime.now(timezone.utc)

    # Locked until commit (or the session closes), so parallel guesses take turns
    # and each one counts.
    record = (
        db.query(SignupOtpCode)
        .filter(SignupOtpCode.email == email)
        .order_by(SignupOtpCode.created_at.desc())
        .with_for_update()
        .first()
    )

    if record is None or record.expires_at < now:
        return OtpVerifyResponse(success=False, error="Code expired or not found. Request a new one.")

    if record.attempts >= _MAX_ATTEMPTS:
        # The row is kept so /start's resend cooldown still applies.
        return OtpVerifyResponse(success=False, error="Too many incorrect attempts. Request a new code.")

    bypassed = _bypass_applies(email)
    if not bypassed and record.code_hash != _hash_code(body.code):
        record.attempts += 1
        db.commit()
        return OtpVerifyResponse(success=False, error="Incorrect code.")

    # Releases the lock, which must not be held during the network calls below.
    db.commit()

    # Signed before the account exists, so a signing failure leaves nothing half done.
    # The SDK raises ValueError when it can't find the account that signs tokens.
    uid = str(uuid.uuid4())
    with firebase_call(ValueError):
        custom_token = firebase_auth.create_custom_token(uid, app=get_firebase_app())

    with firebase_call():
        try:
            firebase_auth.create_user(
                uid=uid,
                email=email,
                password=body.password,
                # A bypass sign-up never proved that they own the address.
                email_verified=not bypassed,
                app=get_firebase_app(),
            )
        except firebase_auth.EmailAlreadyExistsError:
            # Also how two valid requests at once end up with one account.
            return OtpVerifyResponse(success=False, error="An account with this email already exists.")

    # Only now, so a failure above leaves the code usable. Every row for the address,
    # so no older code is left to become the newest.
    db.query(SignupOtpCode).filter(SignupOtpCode.email == email).delete()
    db.commit()
    return OtpVerifyResponse(success=True, custom_token=custom_token.decode("utf-8"))
