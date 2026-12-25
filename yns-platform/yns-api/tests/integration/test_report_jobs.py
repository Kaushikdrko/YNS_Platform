"""Report jobs against a real PostgreSQL: races between two connections, and the migration.

Each race is forced, not left to chance: the second connection starts while the first has
its changes written but not committed.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command
from sqlalchemy import create_engine, event, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.api.attempts import service as attempts
from app.api.reports import jobs, sweep
from app.api.reports import service as reports
from app.api.sessions import answers, scoring
from app.api.sessions.models import AnswerSubmission
from app.models import InterviewTurn, ReportJob, SessionReport
from app.services import scoring_queue, session_store
from tests.integration.local_db import alembic_config
from tests.integration.test_migrations import SESSION_ID, add_session_with_a_turn

# The fixtures are used by name.
from tests.integration.test_reliable_sessions import (  # noqa: F401
    SOURCE,
    ai,
    answer,
    client,
    evaluation,
    finish,
    queue,
    report,
    rows,
    session_id,
    states,
    student,
    submit,
)

pytestmark = pytest.mark.database


class Killed(BaseException):
    """The worker's process ends here, so nothing after it runs."""


def run(database, statement):
    with database.begin() as connection:
        connection.execute(text(statement))


def let_leases_expire(database):
    run(database, "update interview_turns set scoring_claimed_at = scoring_claimed_at - interval '61 s'")
    run(database, "update report_jobs set claimed_at = claimed_at - interval '121 s'")


def lose_tasks(database):
    run(database, "update interview_turns set scoring_queued_at = now() - interval '3 min'")
    run(database, "update report_jobs set queued_at = now() - interval '3 min'")
    run(database, "update interview_attempts set scoring_queued_at = now() - interval '3 min'")


def is_blocked(database, task):
    """True once ``task`` waits for a lock, or False if it ends without waiting."""
    deadline = time.monotonic() + 5
    while not task.done() and time.monotonic() < deadline:
        # A new connection each time: a transaction sees one snapshot of this view.
        with database.connect() as connection:
            if connection.scalar(text(
                "select exists (select from pg_stat_activity "
                "where datname = current_database() and wait_event_type = 'Lock')"
            )):
                return True
        time.sleep(0.01)
    return False


@pytest.fixture
def before_commit(database):
    """Run a function once, when a transaction has written but not committed.

    That is the next transaction, or a later one if ``skip`` says how many to let past.
    """
    installed = []

    def install(function, skip=0):
        waiting = [function] + [lambda: None] * skip

        def hook(_connection):
            if waiting:
                waiting.pop()()

        event.listen(database, "commit", hook)
        installed.append(hook)

    yield install
    for hook in installed:
        event.remove(database, "commit", hook)


@pytest.fixture
def race(database, before_commit):
    """Run ``first``, and start ``second`` just before the first commits.

    Returns both results, after checking that the second had to wait.
    """
    def run_both(first, second):
        blocked = []
        with ThreadPoolExecutor(1) as pool:
            started = []

            def start_second():
                started.append(pool.submit(second))
                blocked.append(is_blocked(database, started[0]))

            before_commit(start_second)
            result = first()
            other = started[0].result(timeout=15)
        assert blocked == [True]
        return result, other

    return run_both


def new_report(session_id):
    return {"session_id": session_id, **report(), "unscored_turns": [1]}


# A report and a late score


@pytest.fixture
def one_failed(client, session_id):
    """A finished interview in direct mode: the first answer is scored, the second failed."""
    submit(client, session_id, 0, "First")
    finish(client, session_id, answer(1, "Second"))
    session_store.save_score(session_store.get_turn(session_id, 0), evaluation(), **SOURCE)
    session_store.save_score(session_store.get_turn(session_id, 1), None, **SOURCE)
    return session_id


def test_a_late_score_waits_for_the_report_and_is_then_refused(client, one_failed, race):
    turns = session_store.get_turns_for_session(one_failed)

    saved, late = race(
        lambda: session_store.write_report(new_report(one_failed), turns),
        lambda: session_store.save_score(turns[1], evaluation(5), **SOURCE),
    )

    assert saved["unscored_turns"] == [1]
    assert late is False
    assert [state[2] for state in states(client, one_failed)] == ["scored", "failed"]


def test_a_report_waits_for_a_late_score_and_is_then_refused(client, one_failed, race, database):
    turns = session_store.get_turns_for_session(one_failed)

    def write():
        with pytest.raises(session_store.ScoresChangedError):
            session_store.write_report(new_report(one_failed), turns)

    late, _refused = race(
        lambda: session_store.save_score(turns[1], evaluation(5), **SOURCE), write
    )

    assert late is True
    assert rows(database, SessionReport) == 0
    assert [state[2] for state in states(client, one_failed)] == ["scored", "scored"]


# Two deliveries


@pytest.fixture
def finished(client, session_id, queue):
    finish(client, session_id, answer(0, "An answer"))
    return session_id


@pytest.fixture
def scored(finished):
    assert scoring.score_queued_answer(finished, 0, 1) == "scored"
    return finished


def test_two_claims_at_once_give_one_worker_the_answer(finished, race):
    turn = session_store.get_turn(finished, 0)

    first, second = race(
        lambda: session_store.claim_answer(turn), lambda: session_store.claim_answer(turn)
    )

    assert first is not None
    assert second is None


def test_two_claims_at_once_give_one_worker_the_report(scored, race):
    first, second = race(lambda: jobs.claim(scored), lambda: jobs.claim(scored))

    assert first is not None
    assert second is None


def test_an_answer_delivered_twice_at_once_makes_one_call(client, finished, ai):
    during = []

    def evaluate(_prompt):
        # This would hit the lock timeout if the first held a lock.
        during.append(scoring.score_queued_answer(finished, 0, 1))
        return evaluation(4)

    ai.evaluate = evaluate

    assert scoring.score_queued_answer(finished, 0, 1) == "scored"

    assert during == ["busy"]
    assert scoring.score_queued_answer(finished, 0, 1) == "skipped"
    assert ai.calls["evaluate"] == 1


def test_a_report_delivered_twice_at_once_makes_one_call(scored, ai, database):
    during = []

    def write(_prompt):
        during.append(reports.write_queued_report(scored))
        return report()

    ai.report = write

    assert reports.write_queued_report(scored) == "written"

    assert during == ["busy"]
    assert reports.write_queued_report(scored) == "skipped"
    assert (ai.calls["report"], rows(database, SessionReport)) == (1, 1)


def test_two_last_scores_at_once_still_queue_the_report(
    client, session_id, queue, ai, database, monkeypatch
):
    submit(client, session_id, 0, "First")
    finish(client, session_id, answer(1, "Second"))
    together = threading.Barrier(2)

    def evaluate(_prompt):
        # Neither is saved until both have been scored.
        together.wait(timeout=10)
        return evaluation()

    ai.evaluate = evaluate
    delivery = threading.local()
    seen = []
    check = scoring.queue_report_if_scored

    def check_after_commit(checked_session_id):
        # Another connection sees only what is committed. If this delivery's own score is
        # not, the other delivery may miss it too, and then neither queues the report.
        with database.connect() as other:
            seen.append(other.scalar(select(InterviewTurn.evaluation_status).where(
                InterviewTurn.session_id == session_id,
                InterviewTurn.turn_index == delivery.index,
            )))
        check(checked_session_id)

    monkeypatch.setattr(scoring, "queue_report_if_scored", check_after_commit)

    def deliver(index):
        delivery.index = index
        return scoring.score_queued_answer(session_id, index, 1)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(deliver, range(2)))

    assert results == ["scored", "scored"]
    assert seen == ["scored", "scored"]
    tasks = [task for task in queue if task[0] == "report"]
    assert len(tasks) in (1, 2)
    # Both may queue it, and it is still written once.
    outcomes = [reports.write_queued_report(session_id) for _task in tasks]
    assert outcomes == ["written", "skipped"][: len(tasks)]
    assert (ai.calls["report"], rows(database, SessionReport)) == (1, 1)


# Workers that die or are too slow


def test_a_worker_that_dies_before_saving_ends_with_one_result(
    client, finished, ai, database, monkeypatch
):
    def die(*_args, **_kwargs):
        raise Killed()

    with monkeypatch.context() as dying:
        dying.setattr(scoring, "save_score", die)
        with pytest.raises(Killed):
            scoring.score_queued_answer(finished, 0, 1)
    assert scoring.score_queued_answer(finished, 0, 1) == "busy"
    let_leases_expire(database)
    assert scoring.score_queued_answer(finished, 0, 1) == "scored"

    with monkeypatch.context() as dying:
        dying.setattr(reports, "write_report", die)
        with pytest.raises(Killed):
            reports.write_queued_report(finished)
    assert reports.write_queued_report(finished) == "busy"
    let_leases_expire(database)
    assert reports.write_queued_report(finished) == "written"

    assert states(client, finished) == [("An answer", 1, "scored")]
    assert rows(database, SessionReport) == 1
    assert ai.calls == {"plan": 1, "evaluate": 2, "report": 2}


def test_a_slow_worker_cannot_save_a_score_after_its_lease(finished, ai, database):
    turn = session_store.get_turn(finished, 0)
    new_claims = []

    def evaluate(_prompt):
        let_leases_expire(database)
        # The new holder is still working when the old one finishes, so only the claim
        # stands in the old one's way.
        new_claims.append(session_store.claim_answer(turn))
        return evaluation(1)

    ai.evaluate = evaluate

    assert scoring.score_queued_answer(finished, 0, 1) == "skipped"

    assert session_store.get_turn(finished, 0) == turn
    # The new one still holds it, and can save.
    assert session_store.save_score(turn, evaluation(4), **SOURCE, claimed_at=new_claims[0])


def test_a_slow_worker_cannot_save_or_end_a_report_after_its_lease(scored, ai, database):
    new_claims = []

    def write(_prompt):
        let_leases_expire(database)
        # The new holder is still working when the old one finishes.
        new_claims.append(jobs.claim(scored))
        return report()

    ai.report = write

    assert reports.write_queued_report(scored) == "skipped"

    assert rows(database, SessionReport) == 0
    assert jobs.claim(scored) is None  # still held by the new one
    assert jobs.finish(scored, new_claims[0], "failed", "report_failed")


# The sweep


def test_two_sweeps_at_once_share_the_work_without_waiting(
    client, session_id, queue, database, before_commit, monkeypatch
):
    submit(client, session_id, 0, "First")
    finish(client, session_id, answer(1, "Second"))
    lose_tasks(database)
    queue.clear()
    monkeypatch.setattr(sweep, "MAX_ROWS", 1)
    # The second runs while the first has its row locked and not yet committed. The steps
    # for reports and revisions commit before the one for answers.
    second = []
    before_commit(lambda: second.append(sweep.sweep()), skip=2)

    first = sweep.sweep()

    assert [first, *second] == [{"requeued": 1, "gave_up": 0}] * 2
    assert sorted(queue) == [(session_id, 0, 1), (session_id, 1, 1)]
    assert sweep.sweep() == {"requeued": 0, "gave_up": 0}


def test_two_sweeps_at_once_queue_a_report_once(scored, queue, database, before_commit):
    lose_tasks(database)
    queue.clear()
    second = []
    # The step for reports commits first.
    before_commit(lambda: second.append(sweep.sweep()))

    assert sweep.sweep() == {"requeued": 1, "gave_up": 0}

    assert second == [{"requeued": 0, "gave_up": 0}]
    assert queue == [("report", scored)]


def test_two_sweeps_at_once_queue_a_revision_once(
    client, scored, database, before_commit, monkeypatch
):
    sent = []
    monkeypatch.setattr(scoring_queue, "add_attempt_task", sent.append)
    assert reports.write_queued_report(scored) == "written"
    session = session_store.get_session_with_plan(scored)
    revision = attempts.save_attempt(session, 0, "A better answer")
    lose_tasks(database)
    sent.clear()
    second = []
    # The step for reports commits first, and the one for revisions next.
    before_commit(lambda: second.append(sweep.sweep()), skip=1)

    assert sweep.sweep() == {"requeued": 1, "gave_up": 0}

    assert second == [{"requeued": 0, "gave_up": 0}]
    assert sent == [revision.id]


# Finishing, and asking again


def test_two_finishes_at_once_create_one_job(client, session_id, queue, database, race):
    submit(client, session_id, 0, "First")
    last = AnswerSubmission(**answer(1, "Second"))

    first, second = race(
        lambda: answers.finish_session(session_id, last),
        lambda: answers.finish_session(session_id, last),
    )

    assert first == second
    assert rows(database, ReportJob) == 1
    assert states(client, session_id) == [("First", 1, "pending"), ("Second", 1, "pending")]


def test_finishing_again_leaves_the_job_and_its_worker_alone(client, scored, database):
    assert jobs.claim(scored) is not None
    run(database, "update report_jobs set requeues = 2")
    saved = select(ReportJob.__table__)
    with database.connect() as connection:
        before = connection.execute(saved).one()
    assert before.claimed_at is not None and before.requeues == 2

    answers.finish_session(scored, None)

    with database.connect() as connection:
        assert connection.execute(saved).one() == before


def test_two_requests_at_once_restart_a_failed_job_once(scored, race):
    claimed_at = jobs.claim(scored)
    assert jobs.finish(scored, claimed_at, "failed", "report_failed")

    first, second = race(lambda: reports._start_job(scored), lambda: reports._start_job(scored))

    assert (first, second) == (True, False)
    assert jobs.get_status(scored) == {"status": "pending", "error_code": None}


# The migration


def test_the_migration_keeps_saved_work_in_both_directions(empty_database):
    config = alembic_config(empty_database)
    command.upgrade(config, "0007")
    engine = create_engine(empty_database)
    turn = "select id, session_id, answer_text, answer_version, evaluation_status from interview_turns"
    try:
        add_session_with_a_turn(engine)
        run(engine, "update interview_turns set answer_text = 'I moved the signs.'")
        run(engine, "insert into interview_attempts (turn_id, answer_text) "
                    "select id, 'I moved three signs.' from interview_turns")
        with engine.connect() as connection:
            before = connection.execute(text(turn)).one()

        command.upgrade(config, "0008")

        with engine.connect() as connection:
            assert connection.execute(text(turn)).one() == before
            assert connection.execute(text(
                "select scoring_claimed_at, scoring_queued_at, scoring_requeues from interview_turns"
            )).one() == (None, None, 0)
            assert connection.execute(text(
                "select scoring_queued_at, scoring_requeues from interview_attempts"
            )).one() == (None, 0)
        # The previous API version doesn't name the new columns.
        run(engine, "insert into interview_turns (session_id, turn_index, question) "
                    f"values ('{SESSION_ID}', 1, '{{}}')")
        run(engine, "delete from interview_turns where turn_index = 1")

        command.downgrade(config, "0007")
        assert not inspect(engine).has_table("report_jobs")
        with engine.connect() as connection:
            assert connection.execute(text(turn)).one() == before
    finally:
        engine.dispose()


def test_a_job_has_a_known_status_and_goes_with_its_session(database):
    add_session_with_a_turn(database)
    with pytest.raises(IntegrityError, match="report_jobs_status_check"):
        run(database, f"insert into report_jobs (session_id, status) values ('{SESSION_ID}', 'lost')")
    run(database, f"insert into report_jobs (session_id) values ('{SESSION_ID}')")

    run(database, "delete from app_users")

    assert rows(database, ReportJob) == 0
