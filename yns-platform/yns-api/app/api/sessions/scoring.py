"""Scoring saved answers with the evaluator.

No transaction is open during an AI call: the answer is read, scored, then
saved only if its version is still the one that was read.

In direct mode the browser's request scores an answer, and the report step scores
what is left. In queue mode a Cloud Task does, through app/worker.py, and the last
score of a finished interview queues its report.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from datetime import datetime
from typing import Any, Callable, Iterable, TypeVar

from sqlalchemy.exc import SQLAlchemyError

from app.api.reports import jobs
from app.api.sessions.errors import api_error
from app.api.sessions.service import load_profile
from app.config import settings
from app.core.assistants.evaluator import evaluate_turn
from app.core.prompts.evaluator_prompt import evaluator_prompt_version
from app.core.schemas.session import FollowUp, PlannedQuestion
from app.core.schemas.student import JobPostingFacts, StudentProfile
from app.services import scoring_queue
from app.services.ai_errors import AIBusyError, AIUnavailableError
from app.services.gemini_client import _classify
from app.services.session_store import (
    claim_answer,
    get_report_for_session,
    get_session_with_plan,
    get_turn,
    get_turns_for_session,
    release_answer,
    save_score,
)

logger = logging.getLogger(__name__)

# A plan has six questions, or eight if it is older, so scoring them all takes at
# most two rounds.
_SCORED_AT_ONCE = 4

_Item = TypeVar("_Item")


def score_turn(session: dict[str, Any], turn_index: int) -> dict[str, Any]:
    """Score one saved answer if it needs it, and return the turn as it now is.

    An AI failure is raised to the caller, and marks the answer ``failed`` unless
    Gemini was too busy to be asked. In queue mode the worker scores it, so the turn is returned as it is.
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
    # A saved report never changes, so this score could not be saved.
    if session["status"] == "completed" and get_report_for_session(session["id"]) is not None:
        return turn

    _score(turn, _scoring_profile(session))
    return get_turn(session["id"], turn_index) or turn


def score_remaining_turns(session: dict[str, Any]) -> None:
    """In direct mode, try every answer without a score. Failures stay marked ``failed``.

    Two failures are raised, after trying them all, because a report written now would
    leave that answer out for good: AIBusyError, when this process is at its limit, and a
    database error, when a result could not be saved.
    """
    turns = [turn for turn in get_turns_for_session(session["id"]) if _needs_score(turn)]
    if not turns:
        return
    profile = _scoring_profile(session)
    unfinished: list[AIBusyError | SQLAlchemyError] = []

    def attempt(turn: dict[str, Any]) -> None:
        try:
            _score(turn, profile)
        except (AIBusyError, SQLAlchemyError) as exc:
            unfinished.append(exc)
        except Exception as exc:
            logger.error("report_scoring_failed", exc_info=exc)

    for_each(turns, attempt)
    if unfinished:
        raise unfinished[0]


def queue_answer(turn: dict[str, Any]) -> None:
    """In queue mode, ask the worker to score a saved answer. Call it after the commit.

    Does nothing while a follow-up is open, so the whole exchange is scored once.
    """
    if scoring_queue.is_on() and not _has_open_follow_up(turn) and _needs_score(turn):
        scoring_queue.add_task(turn)


def queue_remaining_answers(session_id: str) -> None:
    """In queue mode, queue every answer still waiting for a score, or else the report.

    Call it after the commit that finished the interview or restarted its report.
    Never raises: the work is already saved, and the sweep finds what was not queued.
    """
    if not scoring_queue.is_on():
        return
    try:
        turns = [turn for turn in get_turns_for_session(session_id) if is_waiting(turn)]
        if not turns:
            queue_report_if_scored(session_id)
    except SQLAlchemyError as exc:
        logger.error("scoring_not_queued", exc_info=exc)
        return
    # At once, so that a slow Cloud Tasks does not hold up the student once per answer.
    for_each(turns, scoring_queue.add_task)


def queue_report_if_scored(session_id: str) -> None:
    """Queue the report of a finished interview once none of its answers is waiting.

    Call it after committing a score. Before that commit, two last scores saved together
    would each see the other as still waiting, and neither would queue the report.
    """
    # Only a finished interview has a job.
    if jobs.is_pending(session_id) and not any(map(is_waiting, get_turns_for_session(session_id))):
        jobs.queue(session_id)


def score_queued_answer(session_id: str, turn_index: int, answer_version: int) -> str:
    """Score the answer a task names. Returns "scored", "failed", "skipped" or "busy".

    A task may arrive twice or late, so anything that no longer needs this score is
    skipped without an AI call. "busy" means another worker is scoring it now. A
    temporary failure is raised and leaves the answer ``pending``. A permanent one marks
    it ``failed``.

    Makes at most two Gemini calls, the second only after output that did not fit
    the schema. Cloud Tasks does the other retries.
    """
    result = _score_queued(session_id, turn_index, answer_version)
    if result != "busy":
        # After a skip as well: the worker that saved the score may have died before this.
        queue_report_if_scored(session_id)
    return result


def _score_queued(session_id: str, turn_index: int, answer_version: int) -> str:
    turn = get_turn(session_id, turn_index)
    if turn is None or turn["answer_version"] != answer_version or not is_waiting(turn):
        return "skipped"
    # Saving checks this again. Here it only avoids paying for a score we can't keep.
    if get_report_for_session(session_id) is not None:
        return "skipped"
    session = get_session_with_plan(session_id)
    if session is None:
        return "skipped"
    claimed_at = claim_answer(turn)
    if claimed_at is None:
        return "busy"

    # The same line the API writes, so scripts/ai_baseline.py counts this AI call.
    logger.info("session_request", extra={"data": {"session_id": session_id}})
    try:
        evaluation = _evaluate(turn, _scoring_profile(session), retry_temporary=False)
        saved = _save(turn, evaluation, claimed_at)
    except Exception as exc:
        if is_temporary(exc):
            release_answer(turn["id"], claimed_at)
            raise
        logger.error("scoring_failed", exc_info=exc)
        return "failed" if _save(turn, None, claimed_at) else "skipped"
    return "scored" if saved else "skipped"


def is_temporary(error: Exception) -> bool:
    """Whether scoring the same answer later could work."""
    # AIUnavailableError is what call_gemini raises for a network error it classified.
    if isinstance(error, (SQLAlchemyError, AIUnavailableError)):
        return True
    return _classify(error) in ("rate_limited", "unavailable", "timeout")


def for_each(items: Iterable[_Item], action: Callable[[_Item], None]) -> None:
    """Run ``action`` on every item, a few at a time."""
    with ThreadPoolExecutor(_SCORED_AT_ONCE) as pool:
        # Each thread needs its own copy of the context to log the request ID.
        tasks = [pool.submit(copy_context().run, action, item) for item in items]
    for task in tasks:
        task.result()


def _needs_score(turn: dict[str, Any]) -> bool:
    return turn["evaluation_status"] in ("pending", "failed") and bool(turn["answer_text"].strip())


def is_waiting(turn: dict[str, Any]) -> bool:
    """Whether a score is still to come. A skipped or failed answer has none coming."""
    return turn["evaluation_status"] == "pending" and _needs_score(turn)


def _has_open_follow_up(turn: dict[str, Any]) -> bool:
    follow_up = _follow_up(turn)
    return follow_up is not None and follow_up.reply_text is None


def _follow_up(turn: dict[str, Any]) -> FollowUp | None:
    saved = turn.get("follow_up")
    return FollowUp(**saved) if saved else None


def _score(turn: dict[str, Any], profile: StudentProfile) -> None:
    try:
        evaluation = _evaluate(turn, profile)
    except AIBusyError:
        # Gemini was never asked, so this says nothing about the answer. Leave it as it was.
        raise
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


def _save(
    turn: dict[str, Any], evaluation: dict[str, Any] | None, claimed_at: datetime | None = None
) -> bool:
    source = evaluation_provenance(_follow_up(turn))
    return save_score(turn, evaluation, **source, claimed_at=claimed_at)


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
