"""Every limit on follow-up questions, as plain values."""

from dataclasses import replace

import pytest

from app.core.assistants.interviewer import InterviewerResponse
from app.core.interview_controller import (
    MOVE_ON,
    InterviewState,
    NextStep,
    may_follow_up,
    next_step,
)

STATE = InterviewState(
    in_progress=True,
    answer_text="We ran a food drive.",
    answer_version=1,
    already_scored=False,
    has_later_turn=False,
    is_last_question=False,
    follow_ups_on_question=0,
    follow_ups_in_session=2,
)


def suggest(action, text="Which part was yours?"):
    return InterviewerResponse(action=action, response_text=text)


@pytest.mark.parametrize(("action", "kind"), [("PROBE", "probe"), ("REDIRECT", "redirect")])
def test_a_suggested_follow_up_is_asked(action, kind):
    step = next_step(STATE, suggest(action, " Which part was yours? "))

    assert (step.follow_up.kind, step.follow_up.question) == (kind, "Which part was yours?")
    assert (step.follow_up.reply_text, step.transition) == (None, None)


def test_moving_on_passes_the_transition_along():
    suggestion = suggest("ACKNOWLEDGE_AND_ADVANCE", "On to your team.")

    assert next_step(STATE, suggestion) == NextStep(transition="On to your team.")
    # There is nothing to lead to after the last question.
    assert next_step(replace(STATE, is_last_question=True), suggestion) == MOVE_ON


def test_the_last_question_can_have_a_follow_up():
    assert next_step(replace(STATE, is_last_question=True), suggest("PROBE")).follow_up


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
        assert next_step(state, suggest(action)) == MOVE_ON


@pytest.mark.parametrize("suggestion", [None, suggest("PROBE", "  ")])
def test_no_usable_suggestion_moves_on(suggestion):
    assert may_follow_up(STATE)
    assert next_step(STATE, suggestion) == MOVE_ON
