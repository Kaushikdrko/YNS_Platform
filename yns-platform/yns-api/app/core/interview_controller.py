"""What happens after a student answers: one follow-up question, or move on.

The interviewer only suggests. These functions decide, from plain values, with no
database or network.
"""

from dataclasses import dataclass

from app.core.assistants.interviewer import InterviewerResponse
from app.core.schemas.session import FollowUp

MAX_FOLLOW_UPS_PER_QUESTION = 1
MAX_FOLLOW_UPS_PER_SESSION = 3

_KINDS = {"PROBE": "probe", "REDIRECT": "redirect"}


@dataclass(frozen=True)
class InterviewState:
    """The interview as saved, seen from the question that was just answered."""

    in_progress: bool
    answer_text: str
    answer_version: int
    already_scored: bool
    # A later question is saved, so the student has moved on.
    has_later_turn: bool
    is_last_question: bool
    follow_ups_on_question: int
    follow_ups_in_session: int


@dataclass(frozen=True)
class NextStep:
    """Ask ``follow_up`` if there is one. Otherwise move on, saying ``transition``."""

    follow_up: FollowUp | None = None
    transition: str | None = None


MOVE_ON = NextStep()


def may_follow_up(state: InterviewState) -> bool:
    return (
        state.in_progress
        and bool(state.answer_text.strip())
        # An edited answer gets no follow-up.
        and state.answer_version == 1
        # Scoring waits for the end of the exchange, so a scored one is over.
        and not state.already_scored
        and not state.has_later_turn
        and state.follow_ups_on_question < MAX_FOLLOW_UPS_PER_QUESTION
        and state.follow_ups_in_session < MAX_FOLLOW_UPS_PER_SESSION
    )


def next_step(state: InterviewState, suggestion: InterviewerResponse | None) -> NextStep:
    """``suggestion`` is None when the interviewer failed or was not asked."""
    text = suggestion.response_text.strip() if suggestion else ""
    if not text or not may_follow_up(state):
        return MOVE_ON
    kind = _KINDS.get(suggestion.action)
    if kind is not None:
        return NextStep(follow_up=FollowUp(kind=kind, question=text, reply_text=None))
    # The transition leads to the next question, so the last one has none.
    return MOVE_ON if state.is_last_question else NextStep(transition=text)
