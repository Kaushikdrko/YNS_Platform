"""Every limit on follow-up questions, as plain values."""

from dataclasses import replace

import pytest

from app.core.assistants.interviewer import InterviewerResponse
from app.core.interview_controller import (
    InterviewState,
    may_follow_up,
    next_step,
)
from app.core.schemas.session import FollowUp

STATE = InterviewState(
    in_progress=True,
    answer_text="We ran a food drive.",
    answer_version=1,
    already_scored=False,
    has_later_turn=False,
    follow_ups_on_question=0,
    follow_ups_in_session=2,
)


def suggest(action, text="Which part was yours?"):
    return InterviewerResponse(action=action, response_text=text)


@pytest.mark.parametrize(("action", "kind"), [("PROBE", "probe"), ("REDIRECT", "redirect")])
def test_a_suggested_follow_up_is_asked(action, kind):
    follow_up = next_step(STATE, suggest(action, " Which part was yours? "))

    assert follow_up == FollowUp(kind=kind, question="Which part was yours?", reply_text=None)


def test_what_the_interviewer_says_when_moving_on_is_not_used():
    suggestion = suggest("ACKNOWLEDGE_AND_ADVANCE", "Thank you, that was the last question.")

    assert next_step(STATE, suggestion) is None


@pytest.mark.parametrize(
    "change",
    [
        {"in_progress": False},
        {"answer_text": " \n"},
        {"answer_version": 2},
        {"already_scored": True},
        {"has_later_turn": True},
        {"follow_ups_on_question": 1},
        {"follow_ups_in_session": 3},
    ],
    ids=lambda change: next(iter(change)),
)
def test_a_limit_moves_on_whatever_the_interviewer_says(change):
    state = replace(STATE, **change)

    assert not may_follow_up(state)
    for action in ("PROBE", "REDIRECT", "ACKNOWLEDGE_AND_ADVANCE"):
        assert next_step(state, suggest(action)) is None


@pytest.mark.parametrize("suggestion", [None, suggest("PROBE", "  ")])
def test_no_usable_suggestion_moves_on(suggestion):
    assert may_follow_up(STATE)
    assert next_step(STATE, suggestion) is None
