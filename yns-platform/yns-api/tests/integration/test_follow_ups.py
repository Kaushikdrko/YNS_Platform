"""Follow-up questions against a real PostgreSQL: requests at once, and the migration."""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from threading import Barrier

import pytest
from alembic import command
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.sessions import answers, follow_ups
from app.api.sessions.models import AnswerSubmission, FollowUpReply
from app.models import InterviewFollowUp, InterviewTurn
from tests.integration.local_db import alembic_config, migrate
from tests.integration.test_migrations import SESSION_ID, USER_ID, add_session_with_a_turn

# The fixtures are used by name.
from tests.integration.test_reliable_sessions import (  # noqa: F401
    ai,
    answer,
    before_write,
    client,
    detail,
    evaluate,
    evaluation,
    finish,
    next_step,
    queue,
    rows,
    session_id,
    states,
    student,
    submit,
)

pytestmark = pytest.mark.database

PROBE = {"action": "PROBE", "response_text": "Which part was yours?"}


def reply(client, session_id, reply_text, index=0, base_version=1):
    return client.post(
        f"/api/sessions/{session_id}/turns/{index}/follow-up/reply",
        json={"reply_text": reply_text, "base_version": base_version},
    )


# Requests at once


def test_two_requests_at_once_save_one_follow_up_and_both_return_it(
    client, session_id, ai, database
):
    submit(client, session_id, 0, "We ran a food drive.")
    together = Barrier(2)
    questions = iter(["Which part was yours?", "Who did you call?"])

    def suggest_together(_prompt):
        # Both requests have found no follow-up, and neither has saved one.
        together.wait(timeout=10)
        return {**PROBE, "response_text": next(questions)}

    ai.interview = suggest_together
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(
            lambda _number: follow_ups.choose_next_step(session_id, 0, 1), range(2)
        )

    assert first == second
    assert first["follow_up"] is not None
    assert rows(database, InterviewFollowUp) == 1


def test_follow_ups_on_two_questions_at_once_cannot_pass_the_session_limit(
    client, session_id, ai, database, monkeypatch
):
    monkeypatch.setattr("app.core.interview_controller.MAX_FOLLOW_UPS_PER_SESSION", 1)
    submit(client, session_id, 0, "First")
    submit(client, session_id, 1, "Second")
    # Otherwise the first question gets none, because the second is already saved.
    monkeypatch.setattr(follow_ups, "_state", _ignoring_later_turns(follow_ups._state))
    together = Barrier(2)

    def suggest_together(_prompt):
        together.wait(timeout=10)
        return PROBE

    ai.interview = suggest_together
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda index: follow_ups.choose_next_step(session_id, index, 1), range(2)))

    assert rows(database, InterviewFollowUp) == 1


def _ignoring_later_turns(state):
    return lambda *args: replace(state(*args), has_later_turn=False)


@pytest.mark.parametrize("change", ["edit", "next", "finish"])
def test_a_change_during_the_ai_call_is_not_blocked_and_prevents_the_follow_up(
    client, session_id, ai, database, change
):
    submit(client, session_id, 0, "First")
    writes = []

    def change_then_suggest(_prompt):
        # Each of these would hit the lock timeout if the request held a lock.
        response = {
            "edit": lambda: submit(client, session_id, 0, "Second", 1),
            "next": lambda: submit(client, session_id, 1, "Next"),
            "finish": lambda: finish(client, session_id),
        }[change]()
        writes.append(response)
        return PROBE

    ai.interview = change_then_suggest
    response = next_step(client, session_id)

    (write,) = writes
    assert write.status_code == 200, write.text
    assert response.status_code == 200
    assert response.json()["turn"]["follow_up"] is None
    assert rows(database, InterviewFollowUp) == 0


def test_an_edit_and_a_follow_up_saved_at_once_never_both_win(
    client, session_id, ai, database, before_write
):
    submit(client, session_id, 0, "First")
    ai.interview = lambda _prompt: PROBE
    before_write(lambda: time.sleep(0.05))
    together = Barrier(2)

    def edit():
        together.wait(timeout=10)
        try:
            answers.submit_answer(session_id, AnswerSubmission(**answer(0, "Second", 1)))
            return "edited"
        except HTTPException as error:
            return error.detail["code"]

    def ask():
        together.wait(timeout=10)
        try:
            return follow_ups.choose_next_step(session_id, 0, 1)["follow_up"]
        except HTTPException as error:
            # The edit was saved before this request first read the answer.
            assert error.detail["code"] == "answer_conflict"
            return None

    with ThreadPoolExecutor(2) as pool:
        edited, asked = pool.submit(edit), pool.submit(ask)
        results = edited.result(timeout=20), asked.result(timeout=20)

    if results[0] == "edited":
        assert results[1] is None
        assert rows(database, InterviewFollowUp) == 0
    else:
        assert results[0] == "answer_locked"
        assert results[1] is not None
        assert states(client, session_id) == [("First", 1, "pending")]


def test_two_replies_at_once_save_one(client, session_id, ai, before_write):
    submit(client, session_id, 0, "An answer")
    ai.interview = lambda _prompt: PROBE
    next_step(client, session_id)
    before_write(lambda: time.sleep(0.05))
    together = Barrier(2)

    def send(reply_text):
        together.wait(timeout=10)
        try:
            body = FollowUpReply(reply_text=reply_text, base_version=1)
            follow_ups.save_reply(session_id, 0, body)
            return "saved"
        except HTTPException as error:
            return error.detail["code"]

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(send, ["Left tab", "Right tab"]))

    assert sorted(results) == ["follow_up_answered", "saved"]
    (turn,) = detail(client, session_id)["turns"]
    assert turn["follow_up"]["reply_text"] == ("Left tab" if results[0] == "saved" else "Right tab")
    assert turn["answer_version"] == 2


# Scoring


def test_the_exchange_is_queued_after_the_commit_with_no_lock_held(client, session_id, ai, queue):
    ai.interview = lambda _prompt: PROBE
    submit(client, session_id, 0, "An answer")
    next_step(client, session_id)
    assert queue == []

    # The queue fixture fails if the request still holds a lock.
    assert reply(client, session_id, "A reply").status_code == 200
    assert queue == [(session_id, 0, 2)]


def test_a_score_from_before_the_reply_never_appears_after_it(client, session_id, ai):
    ai.interview = lambda _prompt: PROBE
    submit(client, session_id, 0, "An answer")
    writes = []

    def reply_while_scoring(_prompt):
        # This would hit the lock timeout if scoring held a lock.
        writes.append(next_step(client, session_id))
        writes.append(reply(client, session_id, "A reply"))
        return evaluation(5)

    ai.evaluate = reply_while_scoring
    late = evaluate(client, session_id, 0).json()

    ask_response, reply_response = writes
    assert ask_response.status_code == 200, ask_response.text
    assert reply_response.status_code == 200, reply_response.text
    assert (late["answer_version"], late["evaluation"]) == (2, None)
    assert states(client, session_id) == [("An answer", 2, "pending")]


def test_an_open_follow_up_does_not_hold_up_the_finish_or_the_report(client, session_id, ai):
    ai.interview = lambda _prompt: PROBE
    submit(client, session_id, 0, "An answer")
    next_step(client, session_id)

    assert finish(client, session_id).status_code == 200
    report = client.post(f"/api/reports/{session_id}")

    assert report.status_code == 200, report.text
    assert report.json()["unscored_turns"] == []
    (turn,) = detail(client, session_id)["turns"]
    assert turn["follow_up"]["reply_text"] is None


# The table


def follow_up(turn_id, **changes):
    values = {
        "turn_id": turn_id,
        "sequence": 1,
        "kind": "probe",
        "question": "Which part was yours?",
        "created_at": datetime.now(timezone.utc),
    }
    return InterviewFollowUp(**{**values, **changes})


def test_the_table_refuses_a_repeated_sequence_and_an_unknown_kind(database):
    add_session_with_a_turn(database)
    with Session(database) as db:
        turn_id = db.query(InterviewTurn.id).scalar()
        db.add(follow_up(turn_id))
        db.commit()

    for refused, constraint in (
        (follow_up(turn_id), "turn_id_sequence_key"),
        (follow_up(turn_id, sequence=2, kind="grade"), "kind_check"),
        (follow_up(turn_id, sequence=0), "sequence_check"),
    ):
        with Session(database) as db, pytest.raises(IntegrityError, match=constraint):
            db.add(refused)
            db.commit()


@pytest.mark.parametrize("table", ["interview_turns", "app_users"])
def test_deleting_a_turn_or_a_student_removes_the_follow_ups(database, table):
    add_session_with_a_turn(database)
    with Session(database) as db:
        db.add(follow_up(db.query(InterviewTurn.id).scalar()))
        db.commit()

    with database.begin() as connection:
        connection.execute(text(f"delete from {table}"))

    assert rows(database, InterviewFollowUp) == 0


def test_the_migration_keeps_saved_answers_in_both_directions(empty_database):
    config = alembic_config(empty_database)
    command.upgrade(config, "0005")
    engine = create_engine(empty_database)
    try:
        add_session_with_a_turn(engine)

        # Named, because later migrations add columns of their own.
        columns = ", ".join(
            column["name"] for column in inspect(engine).get_columns("interview_turns")
        )

        def turns():
            with engine.connect() as connection:
                return connection.execute(text(f"select {columns} from interview_turns")).all()

        before = turns()
        assert len(before) == 1

        migrate(empty_database)
        assert turns() == before
        with Session(engine) as db:
            assert db.query(InterviewTurn).one().follow_ups == []

        # What the previous version of the API does: it never names the new table.
        with engine.begin() as connection:
            connection.execute(text(
                "insert into interview_turns (session_id, turn_index, question, answer_text) "
                f"values ('{SESSION_ID}', 1, '{{}}', 'An answer')"
            ))
            connection.execute(text("delete from interview_turns where turn_index = 1"))

        command.downgrade(config, "0005")
        assert turns() == before
        with engine.begin() as connection:
            connection.execute(text(f"delete from app_users where id = '{USER_ID}'"))
        assert turns() == []
    finally:
        engine.dispose()
