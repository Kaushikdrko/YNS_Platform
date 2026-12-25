"""Reports written by the worker: the job, its lease, the status and the sweep.

SQLite has no row locks, so races are in tests/integration/test_report_jobs.py. Time
passes here by moving saved times back.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from google.genai.errors import APIError
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError

from app import worker
from app.api.reports import jobs, sweep
from app.api.reports import service as reports
from app.api.sessions import scoring
from app.database import SessionLocal
from app.dependencies import get_current_student
from app.main import app
from app.models import InterviewAttempt, InterviewSession, InterviewTurn, ReportJob, SessionReport
from app.services import gemini_client, scoring_queue, session_store
from app.services.ai_errors import AIBusyError, AITimeoutError
from app.services.session_store import get_turn, save_score
from tests.api.test_scoring_worker import deliver, finish, status, submit, task

SOURCE = {"prompt_version": "1", "model": "fake"}
MARKER = "SYNTHETIC-STUDENT-MARKER-7f3a"
PENDING = {"status": "pending", "error_code": None}


class Killed(BaseException):
    """The worker's process ends here, so nothing after it runs."""


def last_answer(index=0, text="An answer"):
    return {"turn_index": index, "answer_text": text, "base_version": 0}


def write(session_id):
    return TestClient(worker.app).post("/tasks/write-report", json={"session_id": session_id})


def run_sweep():
    response = TestClient(worker.app).post("/tasks/sweep")
    assert response.status_code == 200, response.text
    return response.json()


def ask(client, session_id):
    return client.post(f"/api/reports/{session_id}")


def job_status(client, session_id):
    response = client.get(f"/api/reports/{session_id}/status")
    assert response.status_code == 200, response.text
    return response.json()


def job(session_id):
    with SessionLocal() as db:
        return db.get(ReportJob, session_id)


def turn_row(session_id, index=0):
    with SessionLocal() as db:
        return db.scalar(select(InterviewTurn).where(
            InterviewTurn.session_id == session_id, InterviewTurn.turn_index == index,
        ))


def count(model):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(model))


def change(model, **values):
    with SessionLocal.begin() as db:
        db.execute(update(model).values(**values))


def ago(**time):
    return datetime.now(timezone.utc) - timedelta(**time)


@pytest.fixture
def finished(client, session_id, queue):
    """Finished in queue mode with one answer, whose task has not been delivered."""
    finish(client, session_id, last_answer())
    return session_id


@pytest.fixture
def scored(finished):
    """The same, once the answer has its score and the report is queued."""
    assert deliver(task(finished)).json() == {"result": "scored"}
    return finished


# From finishing to the report


def test_a_report_follows_when_the_student_leaves_after_finishing(
    client, session_id, queue, report_queue, ai
):
    submit(client, session_id, 0, "First")
    finish(client, session_id, last_answer(1, "Second"))
    assert job_status(client, session_id) == PENDING

    first, last = queue
    assert deliver(first).json() == {"result": "scored"}
    assert report_queue == []
    assert deliver(last).json() == {"result": "scored"}
    assert report_queue == [{"session_id": session_id}]
    assert write(session_id).json() == {"result": "written"}

    assert job_status(client, session_id) == {"status": "ready", "error_code": None}
    saved = client.get(f"/api/reports/{session_id}")
    assert (saved.status_code, saved.json()["unscored_turns"]) == (200, [])
    assert ask(client, session_id).json() == saved.json()
    assert (ai.calls, ai.report_calls) == (2, 1)


def test_finishing_queues_the_report_when_every_answer_is_scored(
    client, session_id, queue, report_queue
):
    submit(client, session_id, 0, "An answer")
    deliver(task(session_id))
    assert report_queue == []

    # A skipped last answer has no score to wait for.
    finish(client, session_id, last_answer(1, ""))

    assert (queue, report_queue) == ([], [{"session_id": session_id}])


def test_blank_text_marked_pending_does_not_hold_up_the_report(
    client, session_id, queue, report_queue
):
    submit(client, session_id, 0, "An answer")
    submit(client, session_id, 1, "")
    with SessionLocal.begin() as db:
        db.execute(update(InterviewTurn).where(InterviewTurn.turn_index == 1)
                   .values(evaluation_status="pending"))
    finish(client, session_id)

    deliver(task(session_id))

    assert queue == [task(session_id)]
    assert report_queue == [{"session_id": session_id}]
    assert write(session_id).json() == {"result": "written"}


def test_finishing_again_does_not_start_a_second_job(client, scored, ai):
    ai.report_errors.append(APIError(400, {}))
    assert write(scored).json() == {"result": "failed"}

    finish(client, scored, last_answer())

    assert count(ReportJob) == 1
    assert job_status(client, scored) == {"status": "failed", "error_code": "report_failed"}


def test_an_interview_with_no_answers_gets_no_job(client, session_id, queue, report_queue):
    finish(client, session_id, last_answer(0, ""))

    assert job_status(client, session_id) == {"status": "none", "error_code": None}
    assert (queue, report_queue) == ([], [])
    assert ask(client, session_id).status_code == 400


def test_a_worker_that_dies_before_queueing_the_report_is_covered_by_the_retry(
    finished, report_queue, ai, monkeypatch
):
    with monkeypatch.context() as dying:
        dying.setattr(scoring, "queue_report_if_scored", lambda _id: (_ for _ in ()).throw(Killed()))
        with pytest.raises(Killed):
            scoring.score_queued_answer(finished, 0, 1)
    assert (status(finished), report_queue) == ("scored", [])

    assert deliver(task(finished)).json() == {"result": "skipped"}

    assert report_queue == [{"session_id": finished}]
    assert ai.calls == 1


# The API


def test_asking_again_while_pending_changes_nothing(client, finished, queue, report_queue, ai):
    before = vars(job(finished)) | {"_sa_instance_state": None}
    tasks = list(queue)

    for _ in range(2):
        response = ask(client, finished)
        assert (response.status_code, response.json()) == (202, PENDING)

    assert vars(job(finished)) | {"_sa_instance_state": None} == before
    assert (queue, report_queue) == (tasks, [])
    assert (ai.calls, ai.report_calls) == (0, 0)


def test_an_interview_from_before_this_change_gets_a_job(client, session_id, request, report_queue):
    submit(client, session_id, 0, "Scored")
    submit(client, session_id, 1, "Failed")
    deliver(task(session_id, 0))
    finish(client, session_id)  # in direct mode, so with no job
    save_score(get_turn(session_id, 1), None, **SOURCE)
    queue = request.getfixturevalue("queue")
    assert job_status(client, session_id) == {"status": "none", "error_code": None}

    assert ask(client, session_id).status_code == 202

    assert job_status(client, session_id) == PENDING
    assert queue == [task(session_id, 1)]
    deliver(queue[0])
    assert report_queue == [{"session_id": session_id}]


def test_a_saved_report_without_a_job_is_ready(client, session_id, queue):
    submit(client, session_id, 0, "An answer")
    with SessionLocal.begin() as db:
        db.add(SessionReport(
            session_id=session_id, overall=3, category_breakdown=[], strengths=[], growth_areas=[],
            recommended_next_steps=[], unscored_turns=[], generated_at=datetime.now(timezone.utc),
        ))

    assert job_status(client, session_id) == {"status": "ready", "error_code": None}
    assert ask(client, session_id).status_code == 200
    assert count(ReportJob) == 0


def test_another_student_cannot_see_or_start_a_job(client, finished, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: str(uuid.uuid4()))

    assert client.get(f"/api/reports/{finished}/status").status_code == 403
    assert ask(client, finished).status_code == 403


def test_the_existing_refusals_stay_in_queue_mode(client, session_id, queue, monkeypatch):
    assert ask(client, session_id).json()["detail"]["code"] == "session_not_finished"
    finish(client, session_id, last_answer())
    monkeypatch.setattr(reports, "get_student_profile", lambda _id: None)
    assert ask(client, session_id).status_code == 404


def test_try_again_after_scoring_failed(client, finished, queue, report_queue, ai):
    ai.errors.append(APIError(400, {}))
    assert deliver(task(finished)).json() == {"result": "failed"}
    assert write(finished).json() == {"result": "failed"}
    assert job_status(client, finished) == {"status": "failed", "error_code": "scoring_failed"}
    assert ai.report_calls == 0
    change(InterviewTurn, scoring_requeues=3)
    change(ReportJob, requeues=3)
    queue.clear()

    assert ask(client, finished).status_code == 202

    assert queue == [task(finished)]
    assert (status(finished), turn_row(finished).scoring_requeues, job(finished).requeues) == (
        "pending", 0, 0
    )
    assert job_status(client, finished) == PENDING
    deliver(task(finished))
    assert write(finished).json() == {"result": "written"}


def test_try_again_after_the_report_failed_keeps_the_scores(client, scored, queue, report_queue, ai):
    ai.report_errors.append(APIError(400, {}))
    write(scored)
    queue.clear()
    report_queue.clear()

    assert ask(client, scored).status_code == 202

    assert (queue, report_queue) == ([], [{"session_id": scored}])
    assert write(scored).json() == {"result": "written"}
    assert ai.calls == 1


# Writing the report


def test_a_report_waits_for_every_answer(finished, ai):
    assert write(finished).json() == {"result": "waiting"}

    assert ai.report_calls == 0
    assert (job(finished).status, job(finished).claimed_at) == ("pending", None)


def test_a_report_names_the_answers_it_could_not_score(client, session_id, queue, ai):
    submit(client, session_id, 0, "First")
    finish(client, session_id, last_answer(1, "Unlucky"))
    deliver(task(session_id, 0))
    ai.errors.append(APIError(400, {}))
    deliver(task(session_id, 1))

    assert write(session_id).json() == {"result": "written"}

    assert client.get(f"/api/reports/{session_id}").json()["unscored_turns"] == [1]


@pytest.mark.parametrize(
    "error", [APIError(429, {"error": {"message": MARKER}}), AITimeoutError(), AIBusyError()],
    ids=["rate-limit", "time-limit", "busy"],
)
def test_a_temporary_failure_makes_one_call_and_gives_the_job_back(scored, ai, lines, error):
    ai.report_errors.append(error)

    response = write(scored)

    assert response.status_code == 503
    assert ai.report_calls == 1
    assert (job(scored).status, job(scored).claimed_at) == ("pending", None)
    assert MARKER not in json.dumps(lines()) + response.text
    # No lease to wait out.
    assert write(scored).json() == {"result": "written"}


def test_a_direct_report_still_retries_inside_its_call(client, session_id, ai):
    finish(client, session_id, last_answer())
    ai.report_errors.append(APIError(429, {}))

    assert ask(client, session_id).status_code == 200
    assert ai.report_calls == 2


def test_a_report_task_with_nothing_to_do_makes_no_call(scored, ai):
    write(scored)

    assert write(scored).json() == {"result": "skipped"}
    assert write(str(uuid.uuid4())).json() == {"result": "skipped"}
    assert ai.report_calls == 1


# Leases


def test_a_second_delivery_waits_for_the_first(finished, ai):
    turn = get_turn(finished, 0)
    claimed_at = session_store.claim_answer(turn)

    assert deliver(task(finished)).status_code == 503
    session_store.release_answer(turn["id"], claimed_at)
    assert deliver(task(finished)).json() == {"result": "scored"}

    claimed_at = jobs.claim(finished)
    assert write(finished).status_code == 503
    jobs.release(finished, claimed_at)
    assert write(finished).json() == {"result": "written"}
    assert (ai.calls, ai.report_calls) == (1, 1)


def test_a_worker_that_dies_after_the_reply_is_replaced_and_counted(finished, ai, lines, monkeypatch):
    def die(*_args, **_kwargs):
        raise Killed()

    with monkeypatch.context() as dying:
        dying.setattr(scoring, "save_score", die)
        with pytest.raises(Killed):
            scoring.score_queued_answer(finished, 0, 1)
    assert deliver(task(finished)).status_code == 503
    change(InterviewTurn, scoring_claimed_at=ago(seconds=61))
    assert deliver(task(finished)).json() == {"result": "scored"}

    with monkeypatch.context() as dying:
        dying.setattr(reports, "write_report", die)
        with pytest.raises(Killed):
            reports.write_queued_report(finished)
    assert write(finished).status_code == 503
    change(ReportJob, claimed_at=ago(seconds=121))
    assert write(finished).json() == {"result": "written"}

    # Each was paid for twice and saved once.
    assert (ai.calls, ai.report_calls, count(SessionReport)) == (2, 2, 1)
    repeats = [line["kind"] for line in lines() if line["event"] == "lease_replaced"]
    assert repeats == ["answer", "report"]


def test_a_replaced_worker_can_neither_save_nor_fail_its_work(client, scored, ai):
    old = jobs.claim(scored)
    change(ReportJob, claimed_at=ago(seconds=121))
    new = jobs.claim(scored)
    assert old != new

    assert not jobs.finish(scored, old, "failed", "report_failed")
    jobs.release(scored, old)
    assert jobs.claim(scored) is None

    turn = {**get_turn(scored, 0)}
    change(InterviewTurn, evaluation_status="pending", evaluation=None)
    old = session_store.claim_answer(turn)
    change(InterviewTurn, scoring_claimed_at=ago(seconds=61))
    new = session_store.claim_answer(turn)
    assert not save_score(turn, None, **SOURCE, claimed_at=old)
    assert status(scored) == "pending"
    assert save_score(turn, {"overall": 3}, **SOURCE, claimed_at=new)


def test_editing_an_answer_does_not_wait_for_the_worker_on_the_old_text(client, session_id, queue):
    submit(client, session_id, 0, "First")
    assert session_store.claim_answer(get_turn(session_id, 0)) is not None
    submit(client, session_id, 0, "Second", 1)

    assert deliver(task(session_id, 0, 2)).json() == {"result": "scored"}


# A report matches its scores


def test_no_score_is_saved_after_the_report(client, session_id, ai):
    submit(client, session_id, 0, "First")
    finish(client, session_id, last_answer(1, "Unlucky"))
    save_score(get_turn(session_id, 0), {
        "dimensions": [], "overall": 3, "notable_strengths": [], "notable_gaps": [],
    }, **SOURCE)
    ai.errors.append(APIError(400, {}))
    assert ask(client, session_id).json()["unscored_turns"] == [1]
    ai.calls = 0

    assert not save_score(get_turn(session_id, 1), {"overall": 5}, **SOURCE)
    # Nor is one paid for.
    assert client.post(f"/api/sessions/{session_id}/turns/1/evaluate").json()["evaluation"] is None
    assert (ai.calls, status(session_id, 1)) == (0, "failed")


@pytest.fixture
def score_changes(ai):
    """Another score is saved while the first report is being written."""
    def rescore():
        if ai.report_calls == 1:
            change(InterviewTurn, evaluation={
                "dimensions": [], "overall": 5, "notable_strengths": [], "notable_gaps": [],
            })

    ai.while_reporting = rescore


def test_a_report_of_older_scores_is_not_saved_and_runs_again(client, scored, score_changes, ai):
    assert write(scored).status_code == 503
    assert count(SessionReport) == 0
    assert (job(scored).status, job(scored).claimed_at) == ("pending", None)

    assert write(scored).json() == {"result": "written"}
    assert ai.report_calls == 2


def test_a_direct_report_of_older_scores_can_be_asked_for_again(client, session_id, score_changes):
    finish(client, session_id, last_answer())

    refused = ask(client, session_id)

    assert (refused.status_code, refused.json()["detail"]["code"]) == (503, "scores_changed")
    assert count(SessionReport) == 0
    assert ask(client, session_id).status_code == 200


def test_direct_mode_creates_no_job(client, session_id):
    finish(client, session_id, last_answer())
    assert job_status(client, session_id) == {"status": "none", "error_code": None}

    assert ask(client, session_id).status_code == 200

    assert count(ReportJob) == 0
    assert job_status(client, session_id) == {"status": "ready", "error_code": None}


def test_a_direct_report_settles_a_job_left_from_queue_mode(client, scored, monkeypatch):
    monkeypatch.setattr(scoring_queue, "is_on", lambda: False)

    assert ask(client, scored).status_code == 200

    assert job(scored).status == "ready"


# A direct report when this process is at its limit of Gemini calls


def test_a_busy_answer_holds_back_the_report_and_only_it_is_scored_again(client, session_id, ai):
    submit(client, session_id, 0, "First")
    finish(client, session_id, last_answer(1, "Second"))
    ai.errors.append(AIBusyError())  # for whichever answer asks first

    refused = ask(client, session_id)

    assert (refused.status_code, refused.json()["code"]) == (503, "ai_busy")
    assert int(refused.headers["retry-after"]) > 0
    assert sorted(status(session_id, index) for index in (0, 1)) == ["pending", "scored"]
    assert (count(SessionReport), ai.report_calls, ai.calls) == (0, 0, 2)

    written = ask(client, session_id)

    assert (written.status_code, written.json()["unscored_turns"]) == (200, [])
    assert (ai.report_calls, ai.calls) == (1, 3)


def test_a_score_that_could_not_be_saved_holds_back_the_report(
    client, session_id, ai, monkeypatch
):
    submit(client, session_id, 0, "First")
    finish(client, session_id, last_answer(1, "Second"))

    def fail_one(turn, *args, **kwargs):
        if turn["turn_index"] == 1:
            raise OperationalError(MARKER, {}, Exception(MARKER))
        return save_score(turn, *args, **kwargs)

    with monkeypatch.context() as broken:
        broken.setattr(scoring, "save_score", fail_one)
        refused = ask(client, session_id)

    # The usual reply to a database error. The web app offers to ask again after any 5xx.
    assert refused.status_code == 500
    assert MARKER not in refused.text
    assert (status(session_id, 0), status(session_id, 1)) == ("scored", "pending")
    assert (count(SessionReport), ai.report_calls) == (0, 0)

    written = ask(client, session_id)

    assert (written.status_code, written.json()["unscored_turns"]) == (200, [])
    assert ai.calls == 3  # the scored answer is not paid for again


def test_a_busy_retry_leaves_a_failed_answer_failed(client, session_id, ai):
    submit(client, session_id, 0, "An answer")
    save_score(get_turn(session_id, 0), None, **SOURCE)
    ai.errors.append(AIBusyError())

    response = client.post(f"/api/sessions/{session_id}/turns/0/evaluate")

    assert (response.status_code, response.json()["code"]) == (503, "ai_busy")
    assert status(session_id) == "failed"


def test_a_provider_rate_limit_is_still_a_failed_answer(client, session_id, ai, monkeypatch):
    monkeypatch.setattr(gemini_client, "MAX_ATTEMPTS", 1)
    submit(client, session_id, 0, "First")
    finish(client, session_id, last_answer(1, "Second"))
    ai.errors.append(APIError(429, {}))

    written = ask(client, session_id)

    assert written.status_code == 200
    (unscored,) = written.json()["unscored_turns"]
    assert status(session_id, unscored) == "failed"


# The sweep


def lose_tasks():
    """Every task sent so far was lost, three minutes ago."""
    change(InterviewTurn, scoring_queued_at=ago(minutes=3))
    change(ReportJob, queued_at=ago(minutes=3))
    change(InterviewAttempt, scoring_queued_at=ago(minutes=3))


def test_the_sweep_finishes_an_interview_whose_tasks_were_lost(client, finished, queue, report_queue):
    queue.clear()
    assert run_sweep() == {"requeued": 0, "gave_up": 0}  # queued a moment ago
    lose_tasks()

    assert run_sweep() == {"requeued": 1, "gave_up": 0}
    assert queue == [task(finished)]
    # It was just queued, so the next run leaves it alone.
    assert run_sweep() == {"requeued": 0, "gave_up": 0}

    deliver(queue[0])
    report_queue.clear()
    lose_tasks()
    assert run_sweep() == {"requeued": 1, "gave_up": 0}
    assert report_queue == [{"session_id": finished}]
    write(finished)
    lose_tasks()
    assert run_sweep() == {"requeued": 0, "gave_up": 0}
    assert job_status(client, finished)["status"] == "ready"


def test_the_sweep_leaves_unfinished_interviews_and_live_leases(client, session_id, queue, ai):
    submit(client, session_id, 0, "An answer")
    lose_tasks()
    assert run_sweep() == {"requeued": 0, "gave_up": 0}

    finish(client, session_id)
    lose_tasks()
    change(InterviewTurn, scoring_claimed_at=ago(seconds=30))
    assert run_sweep() == {"requeued": 0, "gave_up": 0}
    change(InterviewTurn, scoring_claimed_at=ago(seconds=61))
    assert run_sweep() == {"requeued": 1, "gave_up": 0}

    deliver(task(session_id))
    lose_tasks()
    change(ReportJob, claimed_at=ago(seconds=90))
    assert run_sweep() == {"requeued": 0, "gave_up": 0}
    change(ReportJob, claimed_at=ago(seconds=121))
    assert run_sweep() == {"requeued": 1, "gave_up": 0}


def test_the_sweep_finds_answers_that_were_never_queued(finished, queue):
    change(InterviewTurn, scoring_queued_at=None)
    assert run_sweep() == {"requeued": 0, "gave_up": 0}

    change(InterviewSession, completed_at=ago(minutes=3))
    assert run_sweep() == {"requeued": 1, "gave_up": 0}


def test_the_sweep_gives_up_on_an_answer_and_moves_the_report_on(
    client, session_id, queue, report_queue, lines
):
    submit(client, session_id, 0, MARKER)
    deliver(task(session_id, 0))
    finish(client, session_id, last_answer(1, MARKER))
    for _ in range(sweep.MAX_REQUEUES):
        lose_tasks()
        assert run_sweep() == {"requeued": 1, "gave_up": 0}
    assert report_queue == []

    lose_tasks()
    assert run_sweep() == {"requeued": 0, "gave_up": 1}

    assert status(session_id, 1) == "failed"
    assert report_queue == [{"session_id": session_id}]
    (line,) = [line for line in lines() if line["event"] == "sweep_gave_up"]
    assert (line["kind"], line["session_id"], line["turn_index"]) == ("answer", session_id, 1)
    assert MARKER not in json.dumps(lines())
    # A late task doesn't bring it back.
    assert deliver(task(session_id, 1)).json() == {"result": "skipped"}
    assert write(session_id).json() == {"result": "written"}
    assert client.get(f"/api/reports/{session_id}").json()["unscored_turns"] == [1]


def test_the_sweep_gives_up_on_a_report(client, scored, report_queue, lines):
    change(ReportJob, requeues=3)
    lose_tasks()

    assert run_sweep() == {"requeued": 0, "gave_up": 1}

    assert job_status(client, scored) == {"status": "failed", "error_code": "gave_up"}
    assert [line["kind"] for line in lines() if line["event"] == "sweep_gave_up"] == ["report"]
    assert ask(client, scored).status_code == 202
    assert write(scored).json() == {"result": "written"}


def test_the_sweep_covers_revisions(client, scored, monkeypatch, lines):
    sent = []
    monkeypatch.setattr(scoring_queue, "add_attempt_task", sent.append)
    saved = client.post(
        f"/api/sessions/{scored}/turns/0/attempts", json={"answer_text": "A better answer"}
    ).json()
    write(scored)
    assert run_sweep() == {"requeued": 0, "gave_up": 0}

    for _ in range(sweep.MAX_REQUEUES):
        lose_tasks()
        assert run_sweep() == {"requeued": 1, "gave_up": 0}
    lose_tasks()
    assert run_sweep() == {"requeued": 0, "gave_up": 1}
    assert sent == [saved["id"]] * 4
    (line,) = [line for line in lines() if line["event"] == "sweep_gave_up"]
    assert (line["kind"], line["attempt_id"]) == ("revision", saved["id"])

    retried = client.post(f"/api/sessions/{scored}/turns/0/attempts/score").json()
    assert retried["evaluation_status"] == "pending"
    with SessionLocal() as db:
        assert db.get(InterviewAttempt, saved["id"]).scoring_requeues == 0


def test_one_sweep_handles_a_limited_number(client, session_id, queue, monkeypatch):
    submit(client, session_id, 0, "First")
    submit(client, session_id, 1, "Second")
    finish(client, session_id, last_answer(2, "Third"))
    queue.clear()
    lose_tasks()
    monkeypatch.setattr(sweep, "MAX_ROWS", 2)

    assert run_sweep() == {"requeued": 2, "gave_up": 0}
    assert run_sweep() == {"requeued": 1, "gave_up": 0}
    assert sorted(added["turn_index"] for added in queue) == [0, 1, 2]


def test_many_lost_answers_do_not_hold_up_a_lost_report_or_revision(
    client, scored, queue, report_queue, monkeypatch
):
    revisions = []
    monkeypatch.setattr(scoring_queue, "add_attempt_task", revisions.append)
    saved = client.post(
        f"/api/sessions/{scored}/turns/0/attempts", json={"answer_text": "A better answer"}
    ).json()
    with SessionLocal.begin() as db:
        other = InterviewSession(
            user_id=str(uuid.uuid4()), session_type="behavioral", status="completed", session_plan={},
            started_at=ago(hours=1), created_at=ago(hours=1), completed_at=ago(hours=1),
        )
        db.add(other)
        db.flush()
        db.add_all(
            InterviewTurn(session_id=other.id, turn_index=index, question={},
                          answer_text="An answer", created_at=ago(hours=1))
            for index in range(sweep.MAX_ROWS + 10)
        )
    for sent in (queue, report_queue, revisions):
        sent.clear()
    lose_tasks()

    assert run_sweep() == {"requeued": sweep.MAX_ROWS, "gave_up": 0}

    assert report_queue == [{"session_id": scored}]
    assert revisions == [saved["id"]]
    assert len(queue) == sweep.MAX_ROWS - 2


def test_the_sweep_refuses_to_run_without_a_queue(finished, monkeypatch):
    monkeypatch.setattr(scoring_queue, "is_on", lambda: False)
    lose_tasks()

    response = TestClient(worker.app, raise_server_exceptions=False).post("/tasks/sweep")

    assert response.status_code == 500
    assert turn_row(finished).scoring_requeues == 0


def test_a_report_task_holds_only_the_session_id(database, ai):
    for body in ({"session_id": MARKER}, {"session_id": str(uuid.uuid4()), "answer_text": MARKER}, {}):
        response = TestClient(worker.app).post("/tasks/write-report", json=body)
        assert response.status_code == 422
        assert MARKER not in response.text
