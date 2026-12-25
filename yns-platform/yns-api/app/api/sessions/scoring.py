"""Scoring saved answers with the evaluator.

No transaction is open during an AI call: the answer is read, scored, then
saved only if its version is still the one that was read.

In direct mode the browser's request scores an answer. In queue mode a Cloud
Task does, through app/worker.py. The report step scores what is left in both.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from typing import Any, Callable

from sqlalchemy.exc import SQLAlchemyError

from app.api.sessions.errors import api_error
from app.api.sessions.service import load_profile
from app.config import settings
from app.core.assistants.evaluator import evaluate_turn
from app.core.prompts.evaluator_prompt import evaluator_prompt_version
from app.core.schemas.session import FollowUp, PlannedQuestion
from app.core.schemas.student import JobPostingFacts, StudentProfile
from app.services import scoring_queue
from app.services.ai_errors import AIUnavailableError
from app.services.gemini_client import _classify
from app.services.session_store import (
    get_report_for_session,
    get_session_with_plan,
    get_turn,
    get_turns_for_session,
    save_score,
)

logger = logging.getLogger(__name__)

# A plan has six questions, or eight if it is older, so scoring them all takes at
# most two rounds.
_SCORED_AT_ONCE = 4

# How long a report waits for the worker. Scoring took up to 4.1 seconds when
# measured, so this leaves about ten for the queue and a worker that is starting.
# With direct scoring (two rounds of 30 seconds) and writing the report (60), the
# request still ends within the browser's 180 seconds.
QUEUE_WAIT_SECONDS = 15.0
_QUEUE_CHECK_SECONDS = 1.0


def score_turn(session: dict[str, Any], turn_index: int) -> dict[str, Any]:
    """Score one saved answer if it needs it, and return the turn as it now is.

    An AI failure marks the answer ``failed`` and is raised to the caller. In
    queue mode the worker scores it, so the turn is returned as it is.
    """
    turn = get_turn(session["id"], turn_index)
    if turn is None:
        raise api_error(404, "turn_not_found", "No answer is saved for this question.")
    if (
        scoring_queue.is_on()
        or not _needs_score(turn)
        or (session["status"] == "in_progress" and _has_open_follow_up(turn))
    ):
        return turn

    _score(turn, _scoring_profile(session))
    return get_turn(session["id"], turn_index) or turn


def score_remaining_turns(session: dict[str, Any]) -> None:
    """Try every answer without a score. Failures are left marked as ``failed``."""
    turns = [turn for turn in get_turns_for_session(session["id"]) if _needs_score(turn)]
    if not turns:
        return
    profile = _scoring_profile(session)

    def attempt(turn: dict[str, Any]) -> None:
        try:
            _score(turn, profile)
        except Exception as exc:
            logger.error("report_scoring_failed", exc_info=exc)

    _for_each(turns, attempt)


def queue_answer(turn: dict[str, Any]) -> None:
    """In queue mode, ask the worker to score a saved answer. Call it after the commit.

    Does nothing while a follow-up is open, so the whole exchange is scored once.
    """
    if scoring_queue.is_on() and not _has_open_follow_up(turn) and _needs_score(turn):
        scoring_queue.add_task(turn)


def queue_remaining_answers(session_id: str) -> None:
    """In queue mode, queue every answer without a score. Call it after the commit.

    Never raises: the interview is already finished, and the report step scores
    whatever was not queued.
    """
    if not scoring_queue.is_on():
        return
    try:
        turns = [turn for turn in get_turns_for_session(session_id) if _needs_score(turn)]
    except SQLAlchemyError as exc:
        logger.error("scoring_not_queued", exc_info=exc)
        return
    # At once, so that a slow Cloud Tasks does not hold up the student once per answer.
    _for_each(turns, scoring_queue.add_task)


def wait_for_queued_scores(session_id: str) -> None:
    """In queue mode, give answers still ``pending`` a short time to be scored."""
    if not scoring_queue.is_on():
        return
    deadline = time.monotonic() + QUEUE_WAIT_SECONDS
    # Each check is its own short transaction, so none is open during the wait.
    while _has_pending(session_id) and time.monotonic() < deadline:
        time.sleep(_QUEUE_CHECK_SECONDS)


def _has_pending(session_id: str) -> bool:
    return any(
        turn["evaluation_status"] == "pending" and _needs_score(turn)
        for turn in get_turns_for_session(session_id)
    )


def score_queued_answer(session_id: str, turn_index: int, answer_version: int) -> str:
    """Score the answer a task names. Returns "scored", "failed" or "skipped".

    A task may arrive twice or late, so anything that no longer needs this score
    is skipped without an AI call. A temporary failure is raised and changes
    nothing. A permanent one marks the answer ``failed``.

    Makes at most two Gemini calls, the second only after output that did not fit
    the schema. Cloud Tasks does the other retries.
    """
    turn = get_turn(session_id, turn_index)
    if turn is None or turn["answer_version"] != answer_version or not _needs_score(turn):
        return "skipped"
    # The saved report says this answer has no score, so a late one would contradict it.
    # A score saved in the few seconds while a report is being written still can.
    if get_report_for_session(session_id) is not None:
        return "skipped"
    session = get_session_with_plan(session_id)
    if session is None:
        return "skipped"

    # The same line the API writes, so scripts/ai_baseline.py counts this AI call.
    logger.info("session_request", extra={"data": {"session_id": session_id}})
    try:
        evaluation = _evaluate(turn, _scoring_profile(session), retry_temporary=False)
    except Exception as exc:
        if is_temporary(exc):
            raise
        logger.error("scoring_failed", exc_info=exc)
        _save(turn, None)
        return "failed"
    _save(turn, evaluation)
    return "scored"


def is_temporary(error: Exception) -> bool:
    """Whether scoring the same answer later could work."""
    # AIUnavailableError is what call_gemini raises for a network error it classified.
    if isinstance(error, (SQLAlchemyError, AIUnavailableError)):
        return True
    return _classify(error) in ("rate_limited", "unavailable", "timeout")


def _for_each(turns: list[dict[str, Any]], action: Callable[[dict[str, Any]], None]) -> None:
    with ThreadPoolExecutor(_SCORED_AT_ONCE) as pool:
        # Each thread needs its own copy of the context to log the request ID.
        tasks = [pool.submit(copy_context().run, action, turn) for turn in turns]
    for task in tasks:
        task.result()


def _needs_score(turn: dict[str, Any]) -> bool:
    return turn["evaluation_status"] in ("pending", "failed") and bool(turn["answer_text"].strip())


def _has_open_follow_up(turn: dict[str, Any]) -> bool:
    follow_up = _follow_up(turn)
    return follow_up is not None and follow_up.reply_text is None


def _follow_up(turn: dict[str, Any]) -> FollowUp | None:
    saved = turn.get("follow_up")
    return FollowUp(**saved) if saved else None


def _score(turn: dict[str, Any], profile: StudentProfile) -> None:
    try:
        evaluation = _evaluate(turn, profile)
    except Exception:
        _save(turn, None)
        raise
    _save(turn, evaluation)


def _evaluate(
    turn: dict[str, Any], profile: StudentProfile, *, retry_temporary: bool = True
) -> dict[str, Any]:
    return evaluate_turn(
        PlannedQuestion(**turn["question"]),
        turn["answer_text"],
        profile,
        follow_up=_follow_up(turn),
        retry_temporary=retry_temporary,
    ).model_dump()


def _save(turn: dict[str, Any], evaluation: dict[str, Any] | None) -> None:
    save_score(turn, evaluation, **evaluation_provenance(_follow_up(turn)))


def evaluation_provenance(follow_up: FollowUp | None) -> dict[str, str]:
    return {
        "prompt_version": evaluator_prompt_version(follow_up),
        "model": settings.gemini_model,
    }


def evaluate_standalone_answer(
    session: dict[str, Any], question: dict[str, Any], answer_text: str, *, retry_temporary: bool
) -> dict[str, Any]:
    """Score the main question without an original answer or follow-up."""
    return _evaluate(
        {"question": question, "answer_text": answer_text},
        _scoring_profile(session),
        retry_temporary=retry_temporary,
    )


def _scoring_profile(session: dict[str, Any]) -> StudentProfile:
    """The student's profile, with the job posting as it was when the session was planned."""
    profile = load_profile(session["user_id"], use_job_posting=False)
    context = session["session_plan"].get("job_posting_context")
    profile.job_posting_facts = JobPostingFacts(**context) if context else None
    return profile
