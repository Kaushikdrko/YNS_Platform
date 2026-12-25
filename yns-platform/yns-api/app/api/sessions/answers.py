"""The rules for saving answers and ending a session.

Each function is one short transaction that starts by locking the session row,
so requests for the same session take turns. No AI calls happen here.
"""

from datetime import datetime, timezone
from itertools import count
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.reports import jobs
from app.api.sessions.errors import api_error
from app.api.sessions.models import AnswerSubmission, SessionTurnDetail
from app.database import SessionLocal
from app.models import InterviewSession, InterviewTurn
from app.services import scoring_queue
from app.services.session_store import turn_to_dict

MAX_ANSWER_LENGTH = 10_000


def submit_answer(session_id: str, answer: AnswerSubmission) -> dict[str, Any]:
    text = clean_text(answer.answer_text)
    with SessionLocal() as db:
        session = lock_session(db, session_id)
        if session.status != "in_progress":
            raise not_in_progress(session)

        turn = _save_answer(db, session, answer, text)
        saved = turn_to_dict(turn)
        db.commit()
        return saved


def finish_session(session_id: str, last_answer: AnswerSubmission | None) -> dict[str, Any]:
    """Finish the interview, saving a last unsaved answer in the same transaction.

    In queue mode that transaction also creates the report job, so a report follows
    even if the student leaves now. Repeating this never creates or restarts one.
    """
    text = clean_text(last_answer.answer_text) if last_answer else ""
    with SessionLocal() as db:
        session = lock_session(db, session_id)
        if session.status == "in_progress":
            if last_answer:
                _save_answer(db, session, last_answer, text)
            session.status = "completed"
            session.completed_at = datetime.now(timezone.utc)
            if scoring_queue.is_on():
                jobs.start(db, session_id, lock_turns(db, session_id))
        elif session.status != "completed" or (
            # Refuse a new answer rather than drop it silently.
            last_answer and not _is_saved(db, session_id, last_answer.turn_index, text)
        ):
            raise not_in_progress(session)

        finished = {
            "session_id": session.id,
            "status": session.status,
            "completed_at": session.completed_at,
        }
        db.commit()
        return finished


def abandon_session(session_id: str) -> None:
    with SessionLocal() as db:
        session = lock_session(db, session_id)
        if session.status == "completed":
            raise not_in_progress(session)
        session.status = "abandoned"
        db.commit()


def apply_answer(
    session: InterviewSession,
    turns: list[InterviewTurn],
    answer: AnswerSubmission,
    text: str,
) -> InterviewTurn:
    """The turn as it should be saved, given every turn saved so far.

    Returns the saved turn untouched when the text is the same, which is what a
    retry looks like.
    """
    index = answer.turn_index
    questions = session.session_plan["questions"]
    saved = {turn.turn_index: turn for turn in turns}
    next_index = next(i for i in count() if i not in saved)
    if not 0 <= index < len(questions) or (index not in saved and index != next_index):
        raise api_error(
            422, "invalid_turn_index", "That question can't be answered right now."
        )

    turn = saved.get(index)
    if turn is not None and (turn.answer_text or "") == text:
        return turn

    if turn is not None and turn.follow_ups:
        raise api_error(
            409, "answer_locked", "This answer can't be changed after a follow-up question."
        )

    current_version = turn.answer_version if turn is not None else 0
    if answer.base_version != current_version:
        raise answer_conflict(turn)

    if turn is None:
        turn = InterviewTurn(session_id=session.id, turn_index=index)
    if not turn.answer_text:
        # Activity counts go by this time, so a skipped question counts from
        # when it is answered. Later edits don't move it.
        turn.created_at = datetime.now(timezone.utc)
    turn.question = questions[index]
    turn.answer_text = text
    turn.answer_version = current_version + 1
    turn.evaluation = None
    turn.evaluation_status = "pending" if text else "not_needed"
    # A worker may still hold the old version. It can't save now, so don't wait for it.
    turn.scoring_claimed_at = None
    return turn


def _save_answer(
    db: Session, session: InterviewSession, answer: AnswerSubmission, text: str
) -> InterviewTurn:
    turn = apply_answer(session, lock_turns(db, session.id), answer, text)
    db.add(turn)
    db.flush()
    return turn


def clean_text(submitted: str) -> str:
    # Postgres text can't hold a NUL character.
    text = submitted.replace("\x00", "").strip()
    if len(text) > MAX_ANSWER_LENGTH:
        raise api_error(
            422,
            "answer_too_long",
            f"Answers can be up to {MAX_ANSWER_LENGTH:,} characters.",
            max_length=MAX_ANSWER_LENGTH,
        )
    return text


def lock_session(db: Session, session_id: str) -> InterviewSession:
    session = db.scalar(
        select(InterviewSession).where(InterviewSession.id == session_id).with_for_update()
    )
    if session is None:
        raise api_error(404, "session_not_found", "Session not found")
    return session


def lock_turns(db: Session, session_id: str) -> list[InterviewTurn]:
    """Every saved turn, locked. Lock the session first.

    The sweep, and an older API version saving a score, lock only the turn. What they
    save between this read and a write would otherwise survive onto the new version.
    """
    turns = select(InterviewTurn).where(InterviewTurn.session_id == session_id)
    return list(db.scalars(turns.with_for_update()))


def _is_saved(db: Session, session_id: str, turn_index: int, text: str) -> bool:
    saved = db.scalar(
        select(InterviewTurn).where(
            InterviewTurn.session_id == session_id, InterviewTurn.turn_index == turn_index
        )
    )
    return saved is not None and (saved.answer_text or "") == text


def not_in_progress(session: InterviewSession) -> Exception:
    return api_error(
        409,
        "session_not_in_progress",
        "This interview has ended, so nothing was changed.",
        status=session.status,
    )


def answer_conflict(turn: InterviewTurn | None) -> Exception:
    current = SessionTurnDetail(**turn_to_dict(turn)).model_dump(mode="json") if turn else None
    return api_error(
        409, "answer_conflict", "This answer was changed somewhere else.", current=current
    )
