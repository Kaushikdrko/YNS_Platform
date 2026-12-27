"""Interview sessions against a real PostgreSQL, with a fake AI provider.

Requests go through the API, except where many have to run at once.
"""

import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from threading import Barrier, Lock
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session

from app.api.reports import service as reports
from app.api.sessions import answers, scoring, service
from app.api.sessions.models import AnswerSubmission, CreateSessionRequest
from app.config import settings
from app.core.assistants import evaluator, interviewer, planner, reporter
from app.core.prompts.evaluator_prompt import EVALUATOR_PROMPT_VERSION
from app.database import SessionLocal
from app.dependencies import get_current_student
from app.main import app
from app.models import (
    AppUser,
    CareerProfile,
    InterviewSession,
    InterviewTurn,
    ReportJob,
    SessionReport,
)
from app.services import scoring_queue, session_store
from app.services.ai_errors import AITimeoutError

pytestmark = pytest.mark.database

AT_ONCE = 20
SOURCE = {"prompt_version": "1", "model": "fake-model"}
LOCK_NOT_AVAILABLE = "55P03"
QUESTIONS = [
    {
        "id": f"q{number}",
        "category": "values",
        "difficulty": "core",
        "text": f"Question {number}?",
        "intent": "Purpose",
        "rubric_focus": ["specificity"],
    }
    for number in range(3)
]


def evaluation(overall=3):
    return {
        "dimensions": [],
        "overall": overall,
        "notable_strengths": ["Specific"],
        "notable_gaps": ["No result"],
    }


def point(text):
    return {"text": text, "quote": None, "question_id": 1}


def report(overall=3):
    return {
        "overall": overall,
        "category_breakdown": [{"category": "values", "score": overall, "notes": "Clear"}],
        "strengths": [point("One"), point("Two")],
        "growth_areas": [point("Three"), point("Four")],
        "recommended_next_steps": ["Five", "Six", "Seven"],
    }


@pytest.fixture
def ai(monkeypatch):
    """Fake AI calls. Replace ``evaluate``, ``interview``, ``report`` or ``plan`` to change one."""
    fake = SimpleNamespace(
        calls=Counter(),
        evaluate=lambda _prompt: evaluation(),
        interview=lambda _prompt: {
            "action": "ACKNOWLEDGE_AND_ADVANCE",
            "response_text": "On to the next one.",
        },
        report=lambda _prompt: report(),
        plan=lambda _prompt: {"session_type": "behavioral", "questions": QUESTIONS},
    )

    def provider(name):
        def call_gemini(*, contents, **_kwargs):
            fake.calls[name] += 1
            return getattr(fake, name)(contents)

        return call_gemini

    monkeypatch.setattr(evaluator, "call_gemini", provider("evaluate"))
    monkeypatch.setattr(interviewer, "call_gemini", provider("interview"))
    monkeypatch.setattr(reporter, "call_gemini", provider("report"))
    monkeypatch.setattr(planner, "call_gemini", provider("plan"))
    return fake


@pytest.fixture
def student(database, monkeypatch):
    """A signed-in student. The app's own database sessions use the test database."""
    # A test that would wait on a lock forever fails instead.
    with database.begin() as connection:
        connection.execute(text(f"ALTER DATABASE {database.url.database} SET lock_timeout = '10s'"))
    monkeypatch.setitem(SessionLocal.kw, "bind", database)

    user_id = add_student("maya@example.org")
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: user_id)
    return user_id


@pytest.fixture
def client(student, ai):
    return TestClient(app)


@pytest.fixture
def session_id(client):
    return create(client)


def add_student(email):
    user_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        db.add(AppUser(id=user_id, email=email, user_type="college_student", created_at=now, updated_at=now))
        db.flush()
        db.add(CareerProfile(user_id=user_id, target_job_title="Engineer", created_at=now, updated_at=now))
        db.commit()
    return user_id


def create(client, **headers):
    response = client.post("/api/sessions/", json={"session_type": "behavioral"}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["session_id"]


def answer(index, answer_text, base_version=0):
    return {"turn_index": index, "answer_text": answer_text, "base_version": base_version}


def submit(client, session_id, *args, **kwargs):
    return client.post(f"/api/sessions/{session_id}/turns", json=answer(*args, **kwargs))


def evaluate(client, session_id, index):
    return client.post(f"/api/sessions/{session_id}/turns/{index}/evaluate")


def next_step(client, session_id, index=0, answer_version=1):
    return client.post(
        f"/api/sessions/{session_id}/turns/{index}/follow-up",
        json={"answer_version": answer_version},
    )


def finish(client, session_id, last_answer=None):
    return client.post(f"/api/sessions/{session_id}/finish", json={"answer": last_answer})


def detail(client, session_id):
    response = client.get(f"/api/sessions/{session_id}")
    assert response.status_code == 200, response.text
    return response.json()


def states(client, session_id):
    """(text, version, status) of every saved answer."""
    return [
        (turn["answer_text"], turn["answer_version"], turn["evaluation_status"])
        for turn in detail(client, session_id)["turns"]
    ]


def rows(database, model):
    with Session(database) as db:
        return db.scalar(select(func.count()).select_from(model))


@pytest.fixture
def before_write():
    """Run a function between the read and the write of an answer."""
    installed = []

    def install(function):
        def hook(_db, _context, _instances):
            function()

        event.listen(Session, "before_flush", hook)
        installed.append(hook)

    yield install
    for hook in installed:
        event.remove(Session, "before_flush", hook)


# Submitting


def test_twenty_identical_submissions_at_once_save_one_answer(
    client, session_id, database, before_write
):
    # Time for the others to read "nothing saved" if nothing makes them wait.
    before_write(lambda: time.sleep(0.05))
    submission = AnswerSubmission(**answer(0, "An answer"))
    together = Barrier(AT_ONCE)

    def send(_number):
        together.wait(timeout=10)
        return answers.submit_answer(session_id, submission)

    with ThreadPoolExecutor(AT_ONCE) as pool:
        results = list(pool.map(send, range(AT_ONCE)))

    assert {result["answer_version"] for result in results} == {1}
    assert len({result["id"] for result in results}) == 1
    assert rows(database, InterviewTurn) == 1
    assert states(client, session_id) == [("An answer", 1, "pending")]


def test_the_session_and_answer_stay_locked_until_the_answer_is_saved(
    client, session_id, database, before_write
):
    assert submit(client, session_id, 0, "First").status_code == 200
    refusals = []

    def try_to_lock():
        for model in (InterviewSession, InterviewTurn):
            with database.connect() as other:
                try:
                    other.execute(select(model.id).with_for_update(nowait=True))
                    refusals.append(None)
                except OperationalError as error:
                    refusals.append(error.orig.pgcode)

    before_write(try_to_lock)

    assert submit(client, session_id, 0, "Second", 1).status_code == 200
    assert refusals == [LOCK_NOT_AVAILABLE, LOCK_NOT_AVAILABLE]


def test_a_retry_returns_the_saved_answer_without_a_new_version(client, session_id):
    first = submit(client, session_id, 0, "An answer")
    retry = submit(client, session_id, 0, " An answer ")

    assert first.status_code == retry.status_code == 200
    assert retry.json() == first.json()
    assert states(client, session_id) == [("An answer", 1, "pending")]


def test_a_retry_after_scoring_returns_the_score(client, session_id):
    submit(client, session_id, 0, "An answer")
    evaluate(client, session_id, 0)

    retry = submit(client, session_id, 0, "An answer").json()

    assert (retry["evaluation_status"], retry["evaluation"]) == ("scored", evaluation())


def test_an_out_of_date_tab_gets_a_conflict_and_overwrites_nothing(client, session_id):
    submit(client, session_id, 0, "First")
    newer = submit(client, session_id, 0, "Second", 1).json()

    response = submit(client, session_id, 0, "From the old tab", 1)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "answer_conflict"
    assert response.json()["detail"]["current"] == newer
    assert states(client, session_id) == [("Second", 2, "pending")]


def test_two_tabs_editing_at_once_save_one_edit(client, session_id, before_write):
    submit(client, session_id, 0, "First")
    before_write(lambda: time.sleep(0.05))
    together = Barrier(2)

    def edit(new_text):
        together.wait(timeout=10)
        try:
            answers.submit_answer(session_id, AnswerSubmission(**answer(0, new_text, 1)))
            return 200
        except HTTPException as error:
            return error.status_code

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(edit, ["Left tab", "Right tab"]))

    assert sorted(results) == [200, 409]
    saved = "Left tab" if results[0] == 200 else "Right tab"
    assert states(client, session_id) == [(saved, 2, "pending")]


@pytest.mark.parametrize("index", [-1, 1, 3, 1000])
def test_a_wrong_index_is_refused_without_an_ai_call(client, session_id, ai, index):
    ai.calls.clear()

    # Nothing is saved yet, so index 1 skips ahead. There are three questions.
    response = submit(client, session_id, index, "An answer")

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_turn_index"
    assert evaluate(client, session_id, index).status_code == 404
    assert states(client, session_id) == []
    assert ai.calls == {}


# Scoring


def test_an_answer_is_saved_without_an_ai_call_and_scored_separately(client, session_id, ai):
    ai.calls.clear()
    assert submit(client, session_id, 0, "An answer").json()["evaluation_status"] == "pending"
    assert ai.calls == {}

    scored = evaluate(client, session_id, 0).json()
    assert (scored["evaluation_status"], scored["evaluation"]) == ("scored", evaluation())

    # Asking again returns the saved score.
    assert evaluate(client, session_id, 0).json() == scored
    assert ai.calls == {"evaluate": 1}


def test_a_skip_is_never_scored(client, session_id, ai):
    ai.calls.clear()
    submit(client, session_id, 0, "")

    assert evaluate(client, session_id, 0).json()["evaluation_status"] == "not_needed"
    assert ai.calls == {}


def test_a_late_score_never_appears_on_a_newer_answer(client, session_id, ai):
    submit(client, session_id, 0, "First")

    def edit_while_scoring(_prompt):
        # This would hit the lock timeout if scoring held a lock.
        assert submit(client, session_id, 0, "Second", 1).status_code == 200
        return evaluation(5)

    ai.evaluate = edit_while_scoring
    late = evaluate(client, session_id, 0).json()

    assert (late["answer_version"], late["evaluation"]) == (2, None)
    assert states(client, session_id) == [("Second", 2, "pending")]


def test_a_late_failure_does_not_mark_a_newer_answer_as_failed(client, session_id, ai):
    submit(client, session_id, 0, "First")

    def edit_then_fail(_prompt):
        submit(client, session_id, 0, "Second", 1)
        raise AITimeoutError()

    ai.evaluate = edit_then_fail

    assert evaluate(client, session_id, 0).status_code == 504
    assert states(client, session_id) == [("Second", 2, "pending")]


def test_a_score_saved_in_the_middle_of_an_edit_does_not_survive_it(
    client, session_id, database, before_write
):
    submit(client, session_id, 0, "First")
    first = session_store.get_turn(session_id, 0)
    late_scores = []
    waited = []

    def score_is_waiting_for_a_lock():
        # A new connection each time: a transaction sees one snapshot of this view.
        with database.connect() as connection:
            return connection.scalar(text(
                "select exists (select from pg_stat_activity "
                "where datname = current_database() and wait_event_type = 'Lock' "
                "and query ilike 'select interview_sessions.id%for update')"
            ))

    with ThreadPoolExecutor(1) as pool:

        def score_now():
            # The edit has read version 1 and not yet written version 2. With no
            # lock on the session, the score is saved here instead of waiting.
            late_score = pool.submit(session_store.save_score, first, evaluation(5), **SOURCE)
            late_scores.append(late_score)
            deadline = time.monotonic() + 5
            waiting = False
            while not waiting and not late_score.done() and time.monotonic() < deadline:
                waiting = score_is_waiting_for_a_lock()
            waited.append(waiting)

        before_write(score_now)
        assert submit(client, session_id, 0, "Second", 1).status_code == 200
        (late_score,) = late_scores
        late_score.result(timeout=10)  # raises if saving the score failed

    assert waited == [True]

    turn = detail(client, session_id)["turns"][0]
    assert (turn["answer_version"], turn["evaluation_status"]) == (2, "pending")
    assert turn["evaluation"] is None


def test_an_ai_timeout_never_loses_the_answer(client, session_id, ai):
    submit(client, session_id, 0, "An answer")

    def time_out(_prompt):
        raise AITimeoutError()

    ai.evaluate = time_out
    assert evaluate(client, session_id, 0).status_code == 504
    assert states(client, session_id) == [("An answer", 1, "failed")]

    ai.evaluate = lambda _prompt: evaluation()
    assert evaluate(client, session_id, 0).json()["evaluation_status"] == "scored"


def test_a_failure_does_not_replace_a_score_saved_meanwhile(client, session_id):
    submit(client, session_id, 0, "An answer")
    read_before_scoring = session_store.get_turn(session_id, 0)
    evaluate(client, session_id, 0)

    session_store.save_score(read_before_scoring, None, **SOURCE)

    assert states(client, session_id) == [("An answer", 1, "scored")]


# Scoring through the queue


@pytest.fixture
def queue(monkeypatch, database):
    """Queue mode. Holds each task, with what another connection could see and lock.

    A scoring task is (session, turn, version), and a report task is ("report", session).
    """
    monkeypatch.setattr(scoring_queue, "settings", replace(
        scoring_queue.settings,
        scoring_mode="queue",
        scoring_queue="projects/p/locations/l/queues/scoring",
        scoring_worker_url="https://worker.example.org",
        scoring_caller_account="caller@example.org",
    ))
    added = []
    one_check = Lock()

    def add_task(turn):
        # Finishing adds tasks from several threads, and two checks would block each other.
        with one_check, Session(database) as other:
            # Refused at once if the request still holds either lock.
            other.scalar(
                select(InterviewSession.id)
                .where(InterviewSession.id == turn["session_id"])
                .with_for_update(nowait=True)
            )
            saved = other.scalar(
                select(InterviewTurn.answer_version)
                .where(InterviewTurn.id == turn["id"])
                .with_for_update(nowait=True)
            )
        assert saved == turn["answer_version"]
        added.append((turn["session_id"], turn["turn_index"], turn["answer_version"]))

    def add_report_task(session_id):
        with one_check, Session(database) as other:
            other.scalar(
                select(InterviewSession.id)
                .where(InterviewSession.id == session_id)
                .with_for_update(nowait=True)
            )
            queued_at = other.scalar(
                select(ReportJob.queued_at).where(ReportJob.session_id == session_id)
            )
        assert queued_at is not None  # saved before the task is added
        added.append(("report", session_id))

    monkeypatch.setattr(scoring_queue, "add_task", add_task)
    monkeypatch.setattr(scoring_queue, "add_report_task", add_report_task)
    return added


def test_tasks_are_added_after_the_commit_with_no_lock_held(client, session_id, queue):
    assert submit(client, session_id, 0, "First").status_code == 200
    assert queue == []
    assert next_step(client, session_id).status_code == 200
    assert finish(client, session_id, answer(1, "Second")).status_code == 200

    assert queue[0] == (session_id, 0, 1)
    assert sorted(queue[1:]) == [(session_id, 0, 1), (session_id, 1, 1)]


def test_an_answer_can_be_edited_while_the_worker_scores_it(client, session_id, ai):
    submit(client, session_id, 0, "First")

    def edit_while_scoring(_prompt):
        # This would hit the lock timeout if the worker held a lock.
        assert submit(client, session_id, 0, "Second", 1).status_code == 200
        return evaluation(5)

    ai.evaluate = edit_while_scoring
    scoring.score_queued_answer(session_id, 0, 1)

    assert states(client, session_id) == [("Second", 2, "pending")]
    assert detail(client, session_id)["turns"][0]["evaluation"] is None


# Finishing


def test_the_last_question_does_not_finish_the_interview(client, session_id):
    for index in range(3):
        submit(client, session_id, index, f"Answer {index}")

    assert detail(client, session_id)["status"] == "in_progress"
    assert submit(client, session_id, 2, "Edited", 1).status_code == 200


def test_finishing_saves_the_last_answer_and_locks_every_answer(client, session_id):
    submit(client, session_id, 0, "First")

    first = finish(client, session_id, answer(1, "Unsaved"))

    assert first.status_code == 200
    assert first.json()["status"] == "completed"
    saved = [("First", 1, "pending"), ("Unsaved", 1, "pending")]
    assert states(client, session_id) == saved

    # Repeats return the same result, with or without the answer.
    completed_at = datetime.fromisoformat(first.json()["completed_at"])
    for repeat in (finish(client, session_id), finish(client, session_id, answer(1, "Unsaved"))):
        assert repeat.status_code == 200
        assert datetime.fromisoformat(repeat.json()["completed_at"]) == completed_at

    # A different answer is refused rather than dropped.
    for late in (
        submit(client, session_id, 0, "Edited", 1),
        submit(client, session_id, 2, "New"),
        finish(client, session_id, answer(0, "Edited", 1)),
        finish(client, session_id, answer(2, "New")),
    ):
        assert late.status_code == 409
        assert late.json()["detail"]["code"] == "session_not_in_progress"
        assert late.json()["detail"]["status"] == "completed"
    assert states(client, session_id) == saved

    # Scoring still works.
    assert evaluate(client, session_id, 1).json()["evaluation_status"] == "scored"


def test_a_misshapen_finish_leaves_the_interview_open(client, session_id):
    unsaved = answer(0, "Unsaved")

    for body in (unsaved, {"anwser": unsaved}):
        assert client.post(f"/api/sessions/{session_id}/finish", json=body).status_code == 422

    assert detail(client, session_id)["status"] == "in_progress"
    assert finish(client, session_id, unsaved).status_code == 200
    assert states(client, session_id) == [("Unsaved", 1, "pending")]


def test_a_conflict_while_finishing_changes_nothing(client, session_id):
    submit(client, session_id, 0, "First")
    submit(client, session_id, 0, "Second", 1)

    response = finish(client, session_id, answer(0, "From the old tab", 1))

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "answer_conflict"
    assert detail(client, session_id)["status"] == "in_progress"
    assert states(client, session_id) == [("Second", 2, "pending")]


@pytest.mark.parametrize("table", ["interview_sessions", "interview_turns"])
def test_a_failure_while_finishing_saves_neither_the_answer_nor_the_finish(
    client, session_id, database, table
):
    """The database refuses one of the two writes, whichever comes first."""
    with database.begin() as connection:
        connection.exec_driver_sql(
            "CREATE FUNCTION refuse() RETURNS trigger LANGUAGE plpgsql "
            "AS $$ BEGIN RAISE EXCEPTION 'forced failure'; END $$"
        )
        connection.exec_driver_sql(
            f"CREATE TRIGGER refuse BEFORE INSERT OR UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION refuse()"
        )

    with pytest.raises(DBAPIError, match="forced failure"):
        answers.finish_session(session_id, AnswerSubmission(**answer(0, "Unsaved")))

    saved = detail(client, session_id)
    assert (saved["status"], saved["completed_at"], saved["turns"]) == ("in_progress", None, [])


def test_abandoning_ends_an_unfinished_session_only(client, session_id):
    def abandon(target):
        return client.patch(f"/api/sessions/{target}", json={"status": "abandoned"})

    assert abandon(session_id).status_code == 200
    assert abandon(session_id).status_code == 200
    assert detail(client, session_id)["status"] == "abandoned"
    for refused in (submit(client, session_id, 0, "Late"), finish(client, session_id)):
        assert refused.status_code == 409
        assert refused.json()["detail"]["status"] == "abandoned"

    finished = create(client)
    finish(client, finished)
    assert abandon(finished).status_code == 409
    assert detail(client, finished)["status"] == "completed"


# Creating and resuming


def test_the_same_key_returns_the_same_session(client, ai):
    first = create(client, **{"Idempotency-Key": "key-1"})

    assert create(client, **{"Idempotency-Key": "key-1"}) == first
    assert ai.calls == {"plan": 1}
    assert create(client, **{"Idempotency-Key": "key-2"}) != first
    assert create(client) != create(client)


def test_a_key_belongs_to_one_student(client, student, monkeypatch):
    first = create(client, **{"Idempotency-Key": "key-1"})
    other = add_student("noah@example.org")
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: other)

    assert create(client, **{"Idempotency-Key": "key-1"}) != first


def test_the_same_key_sent_twice_at_once_saves_one_session(student, ai, database):
    together = Barrier(2)

    def plan(_prompt):
        # Both requests have found no session, and neither has saved one.
        together.wait(timeout=10)
        return {"session_type": "behavioral", "questions": QUESTIONS}

    ai.plan = plan

    def send(_number):
        body = CreateSessionRequest(session_type="behavioral")
        return service.create_session(student, body, "key-1")["id"]

    with ThreadPoolExecutor(2) as pool:
        created = list(pool.map(send, range(2)))

    assert created[0] == created[1]
    assert rows(database, InterviewSession) == 1


def test_the_same_key_with_other_settings_is_refused(client, database):
    create(client, **{"Idempotency-Key": "key-1"})

    response = client.post(
        "/api/sessions/", json={"session_type": "technical"}, headers={"Idempotency-Key": "key-1"}
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "idempotency_key_reused"
    assert rows(database, InterviewSession) == 1


def test_one_key_sent_at_once_with_two_settings_saves_one_and_refuses_one(student, ai, database):
    together = Barrier(2)

    def plan(_prompt):
        together.wait(timeout=10)
        return {"session_type": "behavioral", "questions": QUESTIONS}

    ai.plan = plan

    def send(session_type):
        try:
            service.create_session(student, CreateSessionRequest(session_type=session_type), "key-1")
        except HTTPException as refused:
            return refused.status_code
        return 200

    with ThreadPoolExecutor(2) as pool:
        statuses = sorted(pool.map(send, ["behavioral", "technical"]))

    assert statuses == [200, 409]
    assert rows(database, InterviewSession) == 1


def test_a_refresh_at_any_question_restores_the_interview(client, session_id):
    def unfinished():
        return client.get("/api/sessions/unfinished").json()["session"]

    expected = []
    for index, text_ in enumerate(["An answer", "", "Another answer"]):
        assert unfinished()["session_id"] == session_id
        restored = detail(client, session_id)
        assert restored["status"] == "in_progress"
        assert restored["session_plan"]["questions"] == QUESTIONS
        assert states(client, session_id) == expected

        submit(client, session_id, index, text_)
        expected.append((text_, 1, "pending" if text_ else "not_needed"))

    assert states(client, session_id) == expected
    assert (unfinished()["question_count"], unfinished()["answered_count"]) == (3, 2)

    finish(client, session_id)
    assert unfinished() is None


# Reports


def test_no_strengths_and_a_quote_from_the_end_survive_saving(client, session_id, ai):
    ending = "and in the end nobody came to the second meeting"
    growth = {**point("Say what you did next."), "quote": ending}
    weak = {**report(1), "strengths": [], "growth_areas": [growth, point("Four")]}
    ai.evaluate = lambda _prompt: {**evaluation(1), "notable_strengths": []}
    ai.report = lambda _prompt: weak
    finish(client, session_id, answer(0, "We talked about it for a while. " * 100 + ending))

    written = client.post(f"/api/reports/{session_id}")

    assert written.status_code == 200, written.text
    assert written.json()["report"] == weak
    assert client.get(f"/api/reports/{session_id}").json() == written.json()


def test_a_report_scores_waiting_answers_first_and_is_kept(client, session_id, ai):
    submit(client, session_id, 0, "First")
    finish(client, session_id, answer(1, "Second"))
    ai.calls.clear()

    first = client.post(f"/api/reports/{session_id}")

    assert first.status_code == 200
    assert first.json() == {"report": report(), "unscored_turns": []}
    assert [state[2] for state in states(client, session_id)] == ["scored", "scored"]
    assert client.post(f"/api/reports/{session_id}").json() == first.json()
    assert client.get(f"/api/reports/{session_id}").json() == first.json()
    assert ai.calls == {"evaluate": 2, "report": 1}


def test_a_report_names_the_answers_it_could_not_score(client, session_id, ai):
    submit(client, session_id, 0, "First")
    finish(client, session_id, answer(1, "Unlucky"))

    def fail_one(prompt):
        if "Unlucky" in prompt:
            raise AITimeoutError()
        return evaluation()

    ai.evaluate = fail_one
    response = client.post(f"/api/reports/{session_id}")

    assert response.status_code == 200
    assert response.json()["unscored_turns"] == [1]
    assert [state[2] for state in states(client, session_id)] == ["scored", "failed"]

    # Scoring it later does not change what the saved report covers.
    ai.evaluate = lambda _prompt: evaluation()
    evaluate(client, session_id, 1)
    assert client.get(f"/api/reports/{session_id}").json()["unscored_turns"] == [1]


def test_no_report_is_saved_when_nothing_could_be_scored(client, session_id, ai, database):
    finish(client, session_id, answer(0, "An answer"))

    def time_out(_prompt):
        raise AITimeoutError()

    ai.evaluate = time_out
    response = client.post(f"/api/reports/{session_id}")

    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "scoring_failed"
    assert rows(database, SessionReport) == 0

    ai.evaluate = lambda _prompt: evaluation()
    assert client.post(f"/api/reports/{session_id}").status_code == 200


def test_two_report_requests_at_once_keep_one_report(client, session_id, ai, database):
    finish(client, session_id, answer(0, "An answer"))
    evaluate(client, session_id, 0)
    session = session_store.get_session_with_plan(session_id)
    together = Barrier(2)
    scores = iter([2, 4])

    def write(_prompt):
        # Both requests have found no report, and neither has saved one.
        together.wait(timeout=10)
        return report(next(scores))

    ai.report = write

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(lambda _number: reports.request_report(session), range(2))

    assert first == second
    assert ai.calls["report"] == 2
    assert rows(database, SessionReport) == 1


# Counts on the dashboard and in history


def test_unscored_and_unfinished_work_does_not_distort_the_counts(client, session_id):
    submit(client, session_id, 0, "Scored")
    evaluate(client, session_id, 0)
    submit(client, session_id, 1, "Waiting")
    submit(client, session_id, 2, "")

    stats = client.get("/api/sessions/stats").json()
    assert stats["interviews_completed"] == 0
    assert stats["questions_answered"] == 2
    assert stats["average_feedback_score"] == 60
    assert client.get("/api/sessions/").json() == {"sessions": [], "next_cursor": None}

    finish(client, session_id)
    (summary,) = client.get("/api/sessions/").json()["sessions"]
    assert (summary["answered_count"], summary["average_rating"]) == (2, 3)
    assert client.get("/api/sessions/stats").json()["interviews_completed"] == 1


def limit_of(monkeypatch, number):
    monkeypatch.setattr(
        session_store, "settings", replace(session_store.settings, daily_session_limit=number)
    )


def test_two_starts_at_once_cannot_pass_the_daily_limit(student, ai, database, monkeypatch):
    limit_of(monkeypatch, 1)
    together = Barrier(2)
    count = session_store._reached_daily_limit

    def slow_count(db, user_id):
        reached = count(db, user_id)
        # Without the lock, the other start would count here, before this one saves.
        time.sleep(0.3)
        return reached

    monkeypatch.setattr(session_store, "_reached_daily_limit", slow_count)

    def plan(_prompt):
        # Both have passed the first check. This would time out if a lock were held.
        together.wait(timeout=10)
        return {"session_type": "behavioral", "questions": QUESTIONS}

    ai.plan = plan

    def send(number):
        body = CreateSessionRequest(session_type="behavioral")
        try:
            service.create_session(student, body, f"key-{number}")
        except HTTPException as error:
            return error.status_code
        return 200

    with ThreadPoolExecutor(2) as pool:
        statuses = list(pool.map(send, range(2)))

    assert sorted(statuses) == [200, 429]
    assert rows(database, InterviewSession) == 1


def test_an_evaluation_keeps_its_prompt_version_and_model(client, session_id, ai, database):
    submit(client, session_id, 0, "First")
    evaluate(client, session_id, 0)

    with Session(database) as db:
        source = db.scalar(select(InterviewTurn.evaluation_source))

    assert source == {
        "prompt_version": EVALUATOR_PROMPT_VERSION,
        "model": settings.gemini_model,
        "answer_version": 1,
    }
