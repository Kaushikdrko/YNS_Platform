import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager

import firebase_admin
from fastapi import HTTPException
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials
from firebase_admin.exceptions import FirebaseError
from google.auth.exceptions import GoogleAuthError

from app.config import settings

logger = logging.getLogger(__name__)

_firebase_app: firebase_admin.App | None = None
_firebase_app_lock = threading.Lock()

UNAVAILABLE_MESSAGE = "Sign-in is not available right now. Please try again."

# Our side failing: permission, network, credentials or a Firebase outage.
_UNAVAILABLE = (FirebaseError, GoogleAuthError)
# Also FirebaseErrors, but they mean this token must be refused.
_REFUSED_TOKEN = (
    firebase_auth.InvalidIdTokenError,  # includes expired and revoked
    firebase_auth.UserDisabledError,
    firebase_auth.UserNotFoundError,
)


def get_firebase_app() -> firebase_admin.App:
    global _firebase_app
    if _firebase_app is None:
        # Initializing twice raises, so first requests arriving together take turns.
        with _firebase_app_lock:
            if _firebase_app is None:
                _firebase_app = firebase_admin.initialize_app(
                    credentials.ApplicationDefault(),
                    {"projectId": settings.gcp_project_id},
                )
    return _firebase_app


@contextmanager
def firebase_call(*also_unavailable: type[Exception]) -> Iterator[None]:
    """Turns a Firebase failure into a 502. Catch expected errors inside the block."""
    try:
        yield
    except (*_UNAVAILABLE, *also_unavailable) as exc:
        logger.error("firebase_unavailable", exc_info=exc)
        raise HTTPException(status_code=502, detail=UNAVAILABLE_MESSAGE) from exc


def verify_firebase_token(token: str) -> dict:
    try:
        return firebase_auth.verify_id_token(
            token, app=get_firebase_app(), check_revoked=True
        )
    except Exception as exc:
        # The log formatter keeps only types: a message can quote the token.
        logger.warning("Firebase token verification failed", exc_info=exc)
        if isinstance(exc, _UNAVAILABLE) and not isinstance(exc, _REFUSED_TOKEN):
            raise HTTPException(status_code=502, detail=UNAVAILABLE_MESSAGE) from exc
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc
