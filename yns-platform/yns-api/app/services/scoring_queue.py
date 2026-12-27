"""Asking the worker for a score or a report, through Cloud Tasks.

A task holds only IDs, never what the student wrote. Tasks have no name of their own,
so Cloud Tasks does not refuse duplicates: the worker skips what is already done.
"""

import base64
import json
import logging
import threading
from typing import Any

import google.auth
from google.auth.transport.requests import AuthorizedSession

from app import tracing
from app.config import settings

logger = logging.getLogger(__name__)

# The student is waiting, and a task that was not added is only a delay.
_TIMEOUT_SECONDS = 3.0

_session: AuthorizedSession | None = None
_session_lock = threading.Lock()


def is_on() -> bool:
    return settings.scoring_mode == "queue"


def add_task(turn: dict[str, Any]) -> None:
    """Queue one saved answer. Never raises: if this fails, it stays ``pending``.

    Call it only after the answer is committed, with no transaction open.
    """
    body = {
        "session_id": turn["session_id"],
        "turn_index": turn["turn_index"],
        "answer_version": turn["answer_version"],
    }
    _enqueue("/tasks/score", body, {"session_id": turn["session_id"], "turn_index": turn["turn_index"]})


def add_attempt_task(attempt_id: str) -> None:
    """Queue the immutable revision by ID after committing its answer."""
    body = {"attempt_id": attempt_id}
    _enqueue("/tasks/score-attempt", body, body)


def add_report_task(session_id: str) -> None:
    """Queue the report of a finished interview, after committing its last score.

    It goes to REPORT_QUEUE if that is set, and otherwise shares SCORING_QUEUE.
    """
    body = {"session_id": session_id}
    queue = settings.report_queue.strip() or settings.scoring_queue
    _enqueue("/tasks/write-report", body, body, queue)


def _enqueue(
    path: str, body: dict[str, Any], log_data: dict[str, Any], queue: str | None = None
) -> None:
    try:
        response = _get_session().post(
            f"https://cloudtasks.googleapis.com/v2/{queue or settings.scoring_queue}/tasks",
            json={"task": _task(path, body)},
            timeout=_TIMEOUT_SECONDS,
            # Covers renewing the token as well.
            max_allowed_time=_TIMEOUT_SECONDS,
        )
        # The reply's text is left out of the log. The status is enough to act on.
        if not response.ok:
            _log_failure(log_data, status_code=response.status_code)
    except Exception as exc:
        _log_failure(log_data, exc)


def _task(path: str, body: dict[str, Any]) -> dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    tracing.add_trace_header(headers)
    return {
        "httpRequest": {
            "httpMethod": "POST",
            "url": f"{settings.scoring_worker_url.rstrip('/')}{path}",
            "headers": headers,
            "body": base64.b64encode(json.dumps(body).encode()).decode(),
            "oidcToken": {
                "serviceAccountEmail": settings.scoring_caller_account,
                "audience": settings.scoring_worker_url,
            },
        }
    }


def _get_session() -> AuthorizedSession:
    global _session
    with _session_lock:
        if _session is None:
            credentials, _project = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
            _session = AuthorizedSession(credentials)
        return _session


def _log_failure(
    log_data: dict[str, Any], error: Exception | None = None, status_code: int | None = None
) -> None:
    logger.error(
        "scoring_not_queued",
        exc_info=error,
        extra={"data": {**log_data, "status_code": status_code}},
    )
