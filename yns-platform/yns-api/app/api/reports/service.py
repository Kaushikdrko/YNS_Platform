"""Writing a session's report.

In direct mode the student's request writes it. In queue mode that request only starts a
job (jobs.py), and the worker writes the report once the last answer has its score.
"""

import logging
from datetime import datetime
from typing import Any

from fastapi import HTTPException

from app.api.reports import jobs
from app.api.sessions import scoring
from app.api.sessions.answers import lock_session, lock_turns
from app.api.sessions.errors import api_error
from app.api.sessions.scoring import score_remaining_turns
from app.core.assistants.reporter import generate_report
from app.core.schemas.student import StudentProfile
from app.database import SessionLocal
from app.models import ReportJob, SessionReport
from app.services import scoring_queue
from app.services.ai_errors import AIOutputError
from app.services.profile_store import build_student_profile, get_student_profile
from app.services.session_store import (
    ScoresChangedError,
    get_report_for_session,
    get_session_with_plan,
    get_turns_for_session,
    write_report,
)

logger = logging.getLogger(__name__)


def request_report(session: dict[str, Any]) -> dict[str, Any] | None:
    """The session's report, or None if the worker is going to write it."""
    session_id = session["id"]
    saved = get_report_for_session(session_id)
    if saved is not None:
        return saved

    # Until then the answers can still change.
    if session["status"] != "completed":
        raise api_error(
            409, "session_not_finished", "Finish the interview before generating a report."
        )
    if not _answered(get_turns_for_session(session_id)):
        raise api_error(
            400, "no_answers", "Answer at least one question before generating a report."
        )
    profile = _load_profile(session)

    if not scoring_queue.is_on():
        return _write_now(session, profile)
    if _start_job(session_id):
        scoring.queue_remaining_answers(session_id)
    # The worker may have saved it since the first look.
    return get_report_for_session(session_id)


def _load_profile(session: dict[str, Any]) -> StudentProfile:
    raw_profile = get_student_profile(session["user_id"])
    if raw_profile is None:
        raise HTTPException(status_code=404, detail="Profile not found — complete onboarding first")
    return build_student_profile(raw_profile)


def _start_job(session_id: str) -> bool:
    """Create the report job, or restart a failed one. False if there was nothing to do."""
    with SessionLocal.begin() as db:
        lock_session(db, session_id)
        turns = lock_turns(db, session_id)
        job = db.get(ReportJob, session_id)
        if job is not None and job.status == "pending":
            return False
        if db.get(SessionReport, session_id) is not None:
            return False
        jobs.start(db, session_id, turns)
        return True


def _write_now(session: dict[str, Any], profile: StudentProfile) -> dict[str, Any]:
    """Direct mode. Two requests at once may both pay for a report, and both get the first saved."""
    score_remaining_turns(session)
    turns = get_turns_for_session(session["id"])
    if not _any_scored(turns):
        raise api_error(
            502,
            "scoring_failed",
            "We couldn't score your answers right now. They are saved, so please try again.",
        )
    try:
        return write_report(_generate(session, turns, profile), turns)
    except ScoresChangedError:
        # No task will run this again, so the student has to.
        raise api_error(
            503,
            "scores_changed",
            "One of your scores changed while we wrote your report. Please try again.",
        ) from None


def write_queued_report(session_id: str) -> str:
    """Write the report a task names. Holds the job, but no transaction, during the AI call.

    Returns "written", "skipped" (nothing to do), "waiting" (an answer still needs its
    score, which will queue the report again), "failed", "busy" (another worker has it)
    or "changed" (a score changed meanwhile). A temporary failure is raised.
    """
    claimed_at = jobs.claim(session_id)
    if claimed_at is None:
        return "busy" if jobs.is_pending(session_id) else "skipped"
    try:
        return _write_claimed(session_id, claimed_at)
    except ScoresChangedError:
        jobs.release(session_id, claimed_at)
        return "changed"
    except Exception as exc:
        if scoring.is_temporary(exc):
            jobs.release(session_id, claimed_at)
            raise
        logger.error("report_failed", exc_info=exc)
        return _fail(session_id, claimed_at, "report_failed")


def _write_claimed(session_id: str, claimed_at: datetime) -> str:
    if get_report_for_session(session_id) is not None:
        jobs.finish(session_id, claimed_at, "ready")
        return "skipped"
    session = get_session_with_plan(session_id)
    turns = get_turns_for_session(session_id)
    if any(map(scoring.is_waiting, turns)):
        jobs.release(session_id, claimed_at)
        return "waiting"
    if not _any_scored(turns):
        return _fail(session_id, claimed_at, "scoring_failed")

    # The same line the API writes, so scripts/ai_baseline.py counts this AI call.
    logger.info("session_request", extra={"data": {"session_id": session_id}})
    # Cloud Tasks does the retrying.
    report = _generate(session, turns, _load_profile(session), retry_temporary=False)
    return "written" if write_report(report, turns, claimed_at) is not None else "skipped"


def _fail(session_id: str, claimed_at: datetime, error_code: str) -> str:
    return "failed" if jobs.finish(session_id, claimed_at, "failed", error_code) else "skipped"


def _generate(
    session: dict[str, Any],
    turns: list[dict[str, Any]],
    profile: StudentProfile,
    *,
    retry_temporary: bool = True,
) -> dict[str, Any]:
    """The report as ``write_report`` saves it."""
    answered = _answered(turns)
    try:
        report = generate_report(session, answered, profile, retry_temporary=retry_temporary)
    except ValueError:
        # Its message can quote the student.
        raise AIOutputError() from None
    unscored = [turn["turn_index"] for turn in answered if turn["evaluation"] is None]
    return {"session_id": session["id"], **report.model_dump(), "unscored_turns": unscored}


def _answered(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [turn for turn in turns if turn["answer_text"].strip()]


def _any_scored(turns: list[dict[str, Any]]) -> bool:
    return any(turn["evaluation"] is not None for turn in _answered(turns))
