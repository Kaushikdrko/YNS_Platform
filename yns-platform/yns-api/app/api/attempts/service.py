"""Save and score revisions without changing interview turns."""

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.attempts.comparison import ATTEMPT_ANSWER_VERSION, skill_changes
from app.api.attempts.models import Attempt
from app.api.sessions import scoring
from app.api.sessions.answers import clean_text
from app.api.sessions.errors import api_error
from app.config import settings
from app.core.assistants.quotes import check_evaluation_quotes
from app.core.schemas.evaluation import TurnEvaluation
from app.database import SessionLocal
from app.models import InterviewAttempt, InterviewSession, InterviewTurn
from app.services import scoring_queue
from app.services.session_store import SCORING_LEASE, lease_is_free, log_repeated_work

logger = logging.getLogger(__name__)


def _view(attempt: InterviewAttempt, turn: InterviewTurn) -> Attempt:
    evaluation = None
    if attempt.evaluation_status == "scored" and attempt.evaluation is not None:
        evaluation, _ = check_evaluation_quotes(
            TurnEvaluation.model_validate(attempt.evaluation), attempt.answer_text,
        )
    return Attempt(
        id=attempt.id,
        turn_index=turn.turn_index,
        answer_text=attempt.answer_text,
        evaluation_status=attempt.evaluation_status,
        evaluation=evaluation,
        skill_changes=skill_changes(turn, attempt, evaluation, settings.attempt_score_variation),
    )


def list_attempts(session_id: str) -> list[Attempt]:
    with SessionLocal() as db:
        rows = db.execute(
            select(InterviewAttempt, InterviewTurn)
            .join(InterviewTurn, InterviewTurn.id == InterviewAttempt.turn_id)
            .where(InterviewTurn.session_id == session_id)
            .order_by(InterviewTurn.turn_index)
        ).all()
        return [_view(attempt, turn) for attempt, turn in rows]


def _eligible(turn: InterviewTurn) -> bool:
    return (
        turn.evaluation_status == "scored"
        and turn.evaluation is not None
        and bool((turn.answer_text or "").strip())
    )


def _require_completed(session: dict[str, Any]) -> None:
    if session["status"] != "completed":
        raise api_error(409, "session_not_completed", "Finish the interview before trying an answer again.")


def _require_eligible_turn(db: Session, session_id: str, turn_index: int) -> InterviewTurn:
    turn = db.scalar(select(InterviewTurn).where(
        InterviewTurn.session_id == session_id, InterviewTurn.turn_index == turn_index,
    ))
    if turn is None:
        raise api_error(404, "turn_not_found", "No answer is saved for this question.")
    if not _eligible(turn):
        raise api_error(409, "attempt_unavailable", "Only a scored answer can be tried again.")
    return turn


def _attempt_for_turn(db: Session, turn_id: str) -> InterviewAttempt:
    attempt = db.scalar(select(InterviewAttempt).where(InterviewAttempt.turn_id == turn_id))
    if attempt is None:
        raise api_error(404, "attempt_not_found", "No revision is saved for this question.")
    return attempt


def save_attempt(session: dict[str, Any], turn_index: int, answer_text: str) -> Attempt:
    _require_completed(session)
    text = clean_text(answer_text)
    if not text:
        raise api_error(422, "answer_required", "Write your revised answer before saving it.")

    with SessionLocal.begin() as db:
        turn = _require_eligible_turn(db, session["id"], turn_index)
        # An insert that loses the unique-key race reads the winner's saved answer.
        created_id = db.scalar(
            insert(InterviewAttempt).values(turn_id=turn.id, answer_text=text)
            .on_conflict_do_nothing(index_elements=[InterviewAttempt.turn_id])
            .returning(InterviewAttempt.id)
        )
        attempt = _attempt_for_turn(db, turn.id)
        if attempt.answer_text != text:
            raise api_error(409, "attempt_conflict", "A different revision is already saved for this question.")
        saved = _view(attempt, turn)

    return _dispatch_scoring(saved.id) if created_id else saved


def retry_scoring(session: dict[str, Any], turn_index: int) -> Attempt:
    _require_completed(session)
    with SessionLocal.begin() as db:
        turn = _require_eligible_turn(db, session["id"], turn_index)
        attempt = _attempt_for_turn(db, turn.id)
        if attempt.evaluation_status == "scored":
            return _view(attempt, turn)
        attempt_id = attempt.id
        if attempt.evaluation_status == "failed":
            db.execute(
                update(InterviewAttempt)
                .where(InterviewAttempt.id == attempt_id, InterviewAttempt.evaluation_status == "failed")
                .values(evaluation_status="pending", scoring_requeues=0)
            )

    return _dispatch_scoring(attempt_id)


def _dispatch_scoring(attempt_id: str) -> Attempt:
    if scoring_queue.is_on():
        with SessionLocal.begin() as db:
            # Before sending, so the sweep doesn't queue the same revision too.
            db.execute(
                update(InterviewAttempt)
                .where(InterviewAttempt.id == attempt_id)
                .values(scoring_queued_at=datetime.now(timezone.utc))
            )
        scoring_queue.add_attempt_task(attempt_id)
    else:
        _score_attempt(attempt_id, queued=False)

    with SessionLocal() as db:
        row = db.execute(
            select(InterviewAttempt, InterviewTurn)
            .join(InterviewTurn, InterviewTurn.id == InterviewAttempt.turn_id)
            .where(InterviewAttempt.id == attempt_id)
        ).one_or_none()
        if row is None:
            raise api_error(404, "attempt_not_found", "No revision is saved for this question.")
        return _view(*row)


def score_queued_attempt(attempt_id: str) -> str:
    return _score_attempt(attempt_id, queued=True)


def _score_attempt(attempt_id: str, *, queued: bool) -> str:
    with SessionLocal.begin() as db:
        row = db.execute(
            select(InterviewAttempt, InterviewTurn, InterviewSession)
            .join(InterviewTurn, InterviewTurn.id == InterviewAttempt.turn_id)
            .join(InterviewSession, InterviewSession.id == InterviewTurn.session_id)
            .where(InterviewAttempt.id == attempt_id, InterviewAttempt.evaluation_status == "pending")
        ).one_or_none()
        if row is None:
            return "skipped"
        attempt, turn, session = row
        if session.status != "completed" or not _eligible(turn):
            return "skipped"
        is_repeat = attempt.scoring_claimed_at is not None
        claimed_at = datetime.now(timezone.utc)
        claimed = db.scalar(
            update(InterviewAttempt)
            .where(
                InterviewAttempt.id == attempt_id,
                InterviewAttempt.evaluation_status == "pending",
                lease_is_free(InterviewAttempt.scoring_claimed_at, claimed_at, SCORING_LEASE),
            )
            .values(scoring_claimed_at=claimed_at)
            .execution_options(synchronize_session=False)
            .returning(InterviewAttempt.id)
        )
        if claimed is None:
            return "busy"
        context = {"user_id": session.user_id, "session_plan": session.session_plan}
        question, text = turn.question, attempt.answer_text

    if is_repeat:
        log_repeated_work("revision", attempt_id=attempt_id)
    try:
        evaluation = scoring.evaluate_standalone_answer(
            context, question, text, retry_temporary=not queued,
        )
    except Exception as error:
        if queued and scoring.is_temporary(error):
            _finish_claim(attempt_id, claimed_at)
            raise
        logger.warning("attempt_scoring_failed", extra={
            "data": {"attempt_id": attempt_id, "error_type": type(error).__name__}
        })
        evaluation = None

    status = "scored" if evaluation is not None else "failed"
    source = (
        {**scoring.evaluation_provenance(None), "answer_version": ATTEMPT_ANSWER_VERSION}
        if evaluation is not None else None
    )
    saved = _finish_claim(
        attempt_id, claimed_at,
        evaluation=evaluation, evaluation_status=status, evaluation_source=source,
    )
    return status if saved else "skipped"


def _finish_claim(attempt_id: str, claimed_at: datetime, **values: Any) -> bool:
    """A worker whose lease was replaced cannot save a result or release the new claim."""
    with SessionLocal.begin() as db:
        updated = db.scalar(
            update(InterviewAttempt)
            .where(
                InterviewAttempt.id == attempt_id,
                InterviewAttempt.evaluation_status == "pending",
                InterviewAttempt.scoring_claimed_at == claimed_at,
            )
            .values(scoring_claimed_at=None, **values)
            .execution_options(synchronize_session=False)
            .returning(InterviewAttempt.id)
        )
        return updated is not None
