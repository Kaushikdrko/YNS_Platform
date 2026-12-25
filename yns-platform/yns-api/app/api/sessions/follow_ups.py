"""Follow-up questions: choosing the next step after an answer, and saving a reply.

The same rules as answers.py: short transactions that lock the session first. The
interviewer is called between two of them, so everything is checked again before a
follow-up is saved.
"""

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.api.sessions.answers import (
    answer_conflict,
    clean_text,
    lock_session,
    lock_turns,
    not_in_progress,
)
from app.api.sessions.errors import api_error
from app.api.sessions.models import FollowUpReply
from app.core.assistants.interviewer import InterviewerResponse, get_interviewer_response
from app.core.interview_controller import InterviewState, may_follow_up, next_step
from app.database import SessionLocal
from app.models import InterviewFollowUp, InterviewSession, InterviewTurn
from app.services.session_store import turn_to_dict

logger = logging.getLogger(__name__)

# How many earlier answers the interviewer sees.
_EARLIER_TURNS = 3


def choose_next_step(
    session_id: str, turn_index: int, answer_version: int
) -> tuple[dict[str, Any], str | None]:
    """The turn, with a follow-up if there is one, and a line leading to the next question.

    A saved follow-up is returned without an AI call. If the interviewer fails, the
    interview moves on.
    """
    with SessionLocal() as db:
        session, turns, turn = _lock(db, session_id, turn_index)
        if turn.follow_ups:
            return turn_to_dict(turn), None
        if turn.answer_version != answer_version:
            raise answer_conflict(turn)
        if not may_follow_up(_state(session, turns, turn)):
            return turn_to_dict(turn), None
        exchange = _exchange(session, turns, turn)

    suggestion = _ask_interviewer(exchange)

    # Meanwhile the student may have edited, moved on or finished, or another request
    # may have saved a follow-up.
    with SessionLocal() as db:
        session, turns, turn = _lock(db, session_id, turn_index)
        step = next_step(_state(session, turns, turn), suggestion)
        if step.follow_up:
            turn.follow_ups.append(
                InterviewFollowUp(
                    sequence=len(turn.follow_ups) + 1,
                    kind=step.follow_up.kind,
                    question=step.follow_up.question,
                    created_at=datetime.now(timezone.utc),
                )
            )
        chosen = turn_to_dict(turn)
        db.commit()
        return chosen, step.transition


def save_reply(session_id: str, turn_index: int, reply: FollowUpReply) -> dict[str, Any]:
    """Save the reply to a follow-up, where blank means skip. A reply is final."""
    text = clean_text(reply.reply_text)
    with SessionLocal() as db:
        session, _turns, turn = _lock(db, session_id, turn_index)
        if not turn.follow_ups:
            raise api_error(404, "follow_up_not_found", "This question has no follow-up.")
        follow_up = turn.follow_ups[-1]
        if follow_up.reply_text is not None:
            if follow_up.reply_text == text:
                return turn_to_dict(turn)
            raise api_error(
                409, "follow_up_answered", "This follow-up question was already answered."
            )
        if session.status != "in_progress":
            raise not_in_progress(session)
        if turn.answer_version != reply.base_version:
            raise answer_conflict(turn)

        follow_up.reply_text = text
        follow_up.replied_at = datetime.now(timezone.utc)
        if text:
            # A score of the answer without its reply is out of date.
            turn.answer_version += 1
            turn.evaluation = None
            turn.evaluation_status = "pending"
        saved = turn_to_dict(turn)
        db.commit()
        return saved


def _lock(
    db: Session, session_id: str, turn_index: int
) -> tuple[InterviewSession, list[InterviewTurn], InterviewTurn]:
    session = lock_session(db, session_id)
    turns = lock_turns(db, session_id)
    turn = next((turn for turn in turns if turn.turn_index == turn_index), None)
    if turn is None:
        raise api_error(404, "turn_not_found", "No answer is saved for this question.")
    return session, turns, turn


def _state(
    session: InterviewSession, turns: list[InterviewTurn], turn: InterviewTurn
) -> InterviewState:
    return InterviewState(
        in_progress=session.status == "in_progress",
        answer_text=turn.answer_text or "",
        answer_version=turn.answer_version,
        already_scored=turn.evaluation_status == "scored",
        has_later_turn=any(other.turn_index > turn.turn_index for other in turns),
        is_last_question=turn.turn_index + 1 >= len(session.session_plan["questions"]),
        follow_ups_on_question=len(turn.follow_ups),
        follow_ups_in_session=sum(len(other.follow_ups) for other in turns),
    )


def _exchange(
    session: InterviewSession, turns: list[InterviewTurn], turn: InterviewTurn
) -> dict[str, Any]:
    """What the interviewer is told, as plain values that outlive the transaction."""
    questions = session.session_plan["questions"]
    following = turn.turn_index + 1
    earlier = [
        {
            "question": other.question["text"],
            "answer": other.answer_text,
            "follow_up": turn_to_dict(other)["follow_up"],
        }
        for other in sorted(turns, key=lambda other: other.turn_index)
        if other.turn_index < turn.turn_index and (other.answer_text or "").strip()
    ]
    return {
        "current_question": turn.question["text"],
        "answer": turn.answer_text,
        "recent_turns": earlier[-_EARLIER_TURNS:],
        "next_question": questions[following]["text"] if following < len(questions) else None,
    }


def _ask_interviewer(exchange: dict[str, Any]) -> InterviewerResponse | None:
    try:
        return get_interviewer_response(**exchange)
    except Exception as exc:
        # Whatever went wrong, the interview goes on.
        logger.warning("interviewer_failed", exc_info=exc)
        return None
