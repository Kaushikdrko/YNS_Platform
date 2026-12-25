"""Scoring saved answers with the evaluator.

No transaction is open during an AI call: the answer is read, scored, then
saved only if its version is still the one that was read.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from typing import Any

from app.api.sessions.errors import api_error
from app.api.sessions.service import load_profile
from app.config import settings
from app.core.assistants.evaluator import evaluate_turn
from app.core.prompts.evaluator_prompt import EVALUATOR_PROMPT_VERSION
from app.core.schemas.session import PlannedQuestion
from app.core.schemas.student import JobPostingFacts, StudentProfile
from app.services.session_store import get_turn, get_turns_for_session, save_score

logger = logging.getLogger(__name__)

# A plan has eight questions, so scoring them all takes at most two rounds.
_SCORED_AT_ONCE = 4


def score_turn(session: dict[str, Any], turn_index: int) -> dict[str, Any]:
    """Score one saved answer if it needs it, and return the turn as it now is.

    An AI failure marks the answer ``failed`` and is raised to the caller.
    """
    turn = get_turn(session["id"], turn_index)
    if turn is None:
        raise api_error(404, "turn_not_found", "No answer is saved for this question.")
    if not _needs_score(turn):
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

    with ThreadPoolExecutor(_SCORED_AT_ONCE) as pool:
        # Each thread needs its own copy of the context to log the request ID.
        tasks = [pool.submit(copy_context().run, attempt, turn) for turn in turns]
    for task in tasks:
        task.result()


def _needs_score(turn: dict[str, Any]) -> bool:
    return turn["evaluation_status"] in ("pending", "failed") and bool(turn["answer_text"].strip())


def _score(turn: dict[str, Any], profile: StudentProfile) -> None:
    source = {"prompt_version": EVALUATOR_PROMPT_VERSION, "model": settings.gemini_model}
    try:
        evaluation = evaluate_turn(
            PlannedQuestion(**turn["question"]), turn["answer_text"], profile
        )
    except Exception:
        save_score(turn, None, **source)
        raise
    save_score(turn, evaluation.model_dump(), **source)


def _scoring_profile(session: dict[str, Any]) -> StudentProfile:
    """The student's profile, with the job posting as it was when the session was planned."""
    profile = load_profile(session["user_id"], use_job_posting=False)
    context = session["session_plan"].get("job_posting_context")
    profile.job_posting_facts = JobPostingFacts(**context) if context else None
    return profile
