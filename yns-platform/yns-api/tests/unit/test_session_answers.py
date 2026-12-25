"""The rules for submitting an answer, without a database."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.api.sessions import answers
from app.api.sessions.models import AnswerSubmission
from app.api.sessions.router import _session_duration_minutes
from app.models import InterviewFollowUp, InterviewSession, InterviewTurn

QUESTION = {
    "id": "q",
    "category": "values",
    "difficulty": "core",
    "text": "What problem do you want to solve?",
    "intent": "Purpose",
}
SESSION = InterviewSession(id="s1", session_plan={"questions": [QUESTION] * 3})
LONG_AGO = datetime(2026, 1, 1, tzinfo=timezone.utc)


def turn(index=0, text="First", version=1):
    return InterviewTurn(
        turn_index=index,
        question=QUESTION,
        answer_text=text,
        answer_version=version,
        evaluation={"dimensions": [], "overall": 3, "notable_strengths": ["a"], "notable_gaps": ["b"]},
        evaluation_status="scored",
        created_at=LONG_AGO,
    )


def submit(turns, index, text, base_version):
    answer = AnswerSubmission(turn_index=index, answer_text=text, base_version=base_version)
    return answers.apply_answer(SESSION, turns, answer, text)


def test_a_first_answer_is_version_one_and_waits_for_a_score():
    saved = submit([], 0, "First", 0)

    assert (saved.answer_text, saved.answer_version) == ("First", 1)
    assert (saved.evaluation, saved.evaluation_status) == (None, "pending")


def test_an_edit_raises_the_version_and_clears_the_score():
    saved = submit([turn()], 0, "Second", 1)

    assert (saved.answer_text, saved.answer_version) == ("Second", 2)
    assert (saved.evaluation, saved.evaluation_status) == (None, "pending")
    assert saved.created_at == LONG_AGO


def test_answering_a_skipped_question_counts_from_now():
    saved = submit([turn(text="")], 0, "Finally", 1)

    assert saved.created_at > LONG_AGO


@pytest.mark.parametrize("base_version", [0, 1, 2, 9])
def test_the_same_text_is_a_retry_whatever_the_base_version(base_version):
    existing = turn(version=2)

    assert submit([existing], 0, "First", base_version) is existing
    assert (existing.answer_version, existing.evaluation_status) == (2, "scored")


@pytest.mark.parametrize("base_version", [0, 1, 3])
def test_an_out_of_date_version_conflicts_and_returns_the_saved_answer(base_version):
    existing = turn(text="Newer", version=2)

    with pytest.raises(HTTPException) as error:
        submit([existing], 0, "Stale", base_version)

    assert error.value.status_code == 409
    assert error.value.detail["code"] == "answer_conflict"
    assert error.value.detail["current"]["answer_text"] == "Newer"
    assert error.value.detail["current"]["answer_version"] == 2
    assert (existing.answer_text, existing.answer_version) == ("Newer", 2)


def test_a_version_for_an_unsaved_answer_conflicts():
    with pytest.raises(HTTPException) as error:
        submit([], 0, "First", 1)

    assert error.value.status_code == 409
    assert error.value.detail["current"] is None


@pytest.mark.parametrize("index", [-1, 2, 3, 10**12])
def test_an_index_out_of_range_or_ahead_is_refused(index):
    # Question 0 is saved, so only 0 and 1 are open.
    with pytest.raises(HTTPException) as error:
        submit([turn()], index, "Answer", 0)

    assert error.value.status_code == 422
    assert error.value.detail["code"] == "invalid_turn_index"


def test_answers_are_trimmed_and_limited_to_ten_thousand_characters():
    assert answers.clean_text("  An answer\x00 \n") == "An answer"
    assert len(answers.clean_text(" " + "a" * 10_000)) == 10_000

    with pytest.raises(HTTPException) as error:
        answers.clean_text("a" * 10_001)

    assert error.value.status_code == 422
    assert error.value.detail["code"] == "answer_too_long"
    assert "aaa" not in str(error.value.detail)


def test_the_duration_of_an_interview_resumed_days_later_is_unknown():
    session = {"started_at": LONG_AGO, "completed_at": LONG_AGO + timedelta(minutes=30)}
    assert _session_duration_minutes(session) == 30

    session["completed_at"] = LONG_AGO + timedelta(days=2)
    assert _session_duration_minutes(session) is None


def test_an_answer_with_a_follow_up_is_locked_but_can_be_sent_again():
    locked = turn()
    locked.follow_ups = [InterviewFollowUp(sequence=1, kind="probe", question="Which part?")]

    assert submit([locked], 0, "First", 0) is locked
    for base_version in (0, 1):
        with pytest.raises(HTTPException) as error:
            submit([locked], 0, "Second", base_version)
        assert error.value.status_code == 409
        assert error.value.detail["code"] == "answer_locked"
    assert (locked.answer_text, locked.answer_version) == ("First", 1)
