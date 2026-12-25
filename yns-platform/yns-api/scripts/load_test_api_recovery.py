"""Recovery checks: lost and repeated work must still end in one result each.

From yns-platform/, start the test database, then run this from yns-api/:

    docker compose -f docker-compose.test.yml up -d --wait
    .venv/bin/python -m scripts.load_test_api_recovery

Each check finishes one synthetic interview, with one answer left to score, on its
own API, worker, stand-in queue and database. They run side by side and use the
app's real lease, backoff and sweep times, so allow about 5 minutes. Gemini and
Cloud Tasks are stand-ins. Nothing is written but the lines printed.
"""

import argparse
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from typing import Any, NamedTuple

import httpx
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from scripts import load_test_api_scenario as scenario
from scripts.load_test_api_queue import Stack
from scripts.load_test_api_results import count_provider_calls
from scripts.load_test_api_server import ignore_env_file
from tests.integration import local_db

# The longest check waits for the second sweep, at 4 minutes.
WAIT_SECONDS = 420.0


class Check(NamedTuple):
    name: str
    # Where the first worker is stopped and killed.
    hold: str | None = None
    drop_first: tuple[str, ...] = ()
    duplicate_share: float = 0.0
    # Repeated provider calls the check should show: answers, reports.
    repeats: tuple[int, int] = (0, 0)


CHECKS = (
    Check("kill-call-score", hold="call:score", repeats=(1, 0)),
    Check("kill-call-report", hold="call:report", repeats=(0, 1)),
    Check("kill-save-score", hold="save:score", repeats=(1, 0)),
    Check("kill-save-report", hold="save:report", repeats=(0, 1)),
    Check("dropped-score-task", drop_first=("/tasks/score",)),
    Check("dropped-report-task", drop_first=("/tasks/write-report",)),
    Check("every-task-twice", duplicate_share=1.0),
)


class Saved(NamedTuple):
    answers: int
    scored: int
    reports: int
    job: str | None
    unscored: list[int] | None


def saved_state(engine: Engine, session_id: str) -> Saved:
    from app.models import InterviewTurn, ReportJob, SessionReport

    with Session(engine) as db:
        turns = db.scalars(
            select(InterviewTurn).where(InterviewTurn.session_id == session_id)
        ).all()
        reports = db.scalar(
            select(func.count()).select_from(SessionReport)
            .where(SessionReport.session_id == session_id)
        )
        report = db.get(SessionReport, session_id)
        job = db.get(ReportJob, session_id)
        return Saved(
            len(turns),
            sum(turn.evaluation_status == "scored" and bool(turn.evaluation) for turn in turns),
            reports,
            job.status if job else None,
            report.unscored_turns if report else None,
        )


def problems(check: Check, saved: Saved, calls: dict[str, int], drained: bool) -> list[str]:
    """Why a check failed. Empty if it passed."""
    found = []
    if saved.scored != saved.answers or saved.answers != scenario.QUESTIONS:
        found.append(f"{saved.scored} of {saved.answers} answers have a score")
    if saved.reports != 1 or saved.job != "ready" or saved.unscored != []:
        found.append(f"{saved.reports} reports, job {saved.job}, unscored {saved.unscored}")
    repeats = (calls["answer_repeats"], calls["report_repeats"])
    if repeats != check.repeats:
        found.append(f"repeated calls (answers, reports) {repeats}, expected {check.repeats}")
    if not drained:
        found.append("tasks were still being retried")
    return found


def run_check(check: Check, url: Any, engine: Engine, interview: scenario.Interview) -> bool:
    stack = Stack(
        url, hold=check.hold, drop_first=check.drop_first, duplicate_share=check.duplicate_share
    )
    try:
        port = stack.read()["port"]
        start = time.monotonic()
        httpx.post(
            f"http://127.0.0.1:{port}/api/sessions/{interview.session_id}/finish",
            headers={"Authorization": f"Bearer {interview.user_id}"},
            timeout=60, trust_env=False,
        ).raise_for_status()
        if check.hold:
            if not stack.holding.wait(timeout=60):
                print(f"FAIL {check.name}: the worker never reached {check.hold}", flush=True)
                return False
            start = time.monotonic()
            stack.restart_worker()
        deadline = start + WAIT_SECONDS
        while time.monotonic() < deadline:
            saved = saved_state(engine, interview.session_id)
            if saved.job in ("ready", "failed"):
                break
            time.sleep(1)
        seconds = time.monotonic() - start
        drained = stack.queue.wait_idle(max(0.0, deadline - time.monotonic()))
        calls = count_provider_calls(list(stack.subjects))
        found = problems(check, saved_state(engine, interview.session_id), calls, drained)
        tasks = stack.queue.counts()
        since = "the kill" if check.hold else "the finish"
        print(
            f"{'FAIL' if found else 'pass'} {check.name}: recovered {seconds:.0f} s after {since}; "
            f"calls {calls['answer_calls']} score + {calls['report_calls']} report, repeated "
            f"{calls['answer_repeats']} + {calls['report_repeats']}; tasks sent {tasks['sent']}, "
            f"retried {tasks['retried']}, dropped {tasks['dropped']}, twice "
            f"{tasks['delivered_twice']}, requeued by sweep {tasks['swept']}"
            + (f" -- {'; '.join(found)}" if found else ""),
            flush=True,
        )
        return not found
    finally:
        stack.close()


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="+", choices=[check.name for check in CHECKS])
    options = parser.parse_args(arguments)
    checks = [check for check in CHECKS if not options.only or check.name in options.only]
    # Before anything imports ``app``, which would load .env into this process.
    ignore_env_file()
    try:
        server = local_db.database_url()
    except local_db.UnsafeDatabaseURL as error:
        raise SystemExit(str(error)) from None
    if problem := local_db.connection_problem(server):
        raise SystemExit(
            f"Cannot reach the test database ({problem}). Start it: {local_db.START_COMMAND}"
        )
    # This process only needs the models. Its own engine must never connect.
    os.environ["DATABASE_URL"] = local_db.UNREACHABLE

    with ExitStack() as cleanup:
        prepared = []
        # One at a time: Alembic can't migrate two databases at once in one process.
        for check in checks:
            url = cleanup.enter_context(local_db.temporary_database(server))
            local_db.checked_url(url.render_as_string(hide_password=False))
            local_db.migrate(url)
            engine = create_engine(url, poolclass=NullPool)
            cleanup.callback(engine.dispose)
            students = scenario.seed_students(engine, finishers=1, savers=0)
            prepared.append((check, url, engine, students.finishers[0]))
        print(f"Running {len(prepared)} checks. Allow about 5 minutes.", flush=True)
        with ThreadPoolExecutor(len(prepared)) as pool:
            passed = list(pool.map(lambda item: run_check(*item), prepared))
    print(f"{sum(passed)} of {len(passed)} passed. Gemini and Cloud Tasks were stand-ins.")
    if not all(passed):
        sys.exit(1)


if __name__ == "__main__":
    main()
