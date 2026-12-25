"""A skipped question follows the same rules as an answer, with blank text."""

from app.api.sessions.answers import apply_answer
from app.api.sessions.models import AnswerSubmission
from app.models import InterviewSession, InterviewTurn

SESSION = InterviewSession(id="s1", session_plan={"questions": [{"id": "q1"}, {"id": "q2"}]})


def skip(turns, index=0, base_version=0):
    answer = AnswerSubmission(turn_index=index, answer_text="", base_version=base_version)
    return apply_answer(SESSION, turns, answer, "")


def test_a_skip_is_saved_as_a_blank_answer_that_needs_no_score():
    turn = skip([])

    assert (turn.answer_text, turn.answer_version) == ("", 1)
    assert (turn.evaluation, turn.evaluation_status) == (None, "not_needed")
    assert turn.question == {"id": "q1"}


def test_the_question_after_a_skip_can_be_answered():
    turn = apply_answer(
        SESSION,
        [skip([])],
        AnswerSubmission(turn_index=1, answer_text="An answer", base_version=0),
        "An answer",
    )

    assert (turn.turn_index, turn.evaluation_status) == (1, "pending")


def test_skipping_an_answered_question_clears_its_score():
    answered = InterviewTurn(
        turn_index=0,
        answer_text="An answer",
        answer_version=1,
        evaluation={"overall": 4},
        evaluation_status="scored",
    )

    turn = skip([answered], base_version=1)

    assert (turn.answer_text, turn.answer_version) == ("", 2)
    assert (turn.evaluation, turn.evaluation_status) == (None, "not_needed")


def test_repeating_a_skip_changes_nothing():
    saved = skip([])

    assert skip([saved]) is saved
    assert saved.answer_version == 1
