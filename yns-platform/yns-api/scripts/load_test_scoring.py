"""How many scoring tasks one worker handles at once, with a fake AI provider.

From yns-platform/, start the test database, then run this from yns-api/:

    docker compose -f docker-compose.test.yml up -d --wait
    .venv/bin/python -m scripts.load_test_scoring

It starts the real worker on this machine and sends it tasks directly, without
Cloud Tasks. Everything is written to a new database on the local test server,
which is dropped at the end. Any other database address is refused. Use the
results to choose the worker's concurrency and connection limit and the queue's
rate. The worker shares one process with the sender, so real throughput may be higher.
"""

import argparse
import logging
import os
import random
import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Iterator, NamedTuple

import httpx
import uvicorn
from google.genai.errors import APIError
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from scripts.ai_baseline import percentile
from tests.integration import local_db

# Nothing from ``app`` is imported up here: it connects to whatever DATABASE_URL
# holds when it is first imported, and .env points at staging.

QUESTION = {
    "id": "q1",
    "category": "values",
    "difficulty": "core",
    "text": "What problem do you want to solve?",
    "intent": "Purpose",
    "rubric_focus": ["specificity"],
}
# Synthetic, and about as long as a spoken answer.
ANSWER = "I want to help new students in my town find a quiet place to study. " * 12
EVALUATION = {
    "dimensions": [
        {"name": "specificity", "score": 3, "rationale": "Names a place.", "quote": None}
    ],
    "overall": 3,
    "notable_strengths": ["Specific"],
    "notable_gaps": ["Add a result."],
}


class FakeProvider:
    """Stands in for the Gemini client. Fails with a 429, which is retried."""

    def __init__(self, delay: float, failure_rate: float) -> None:
        self.models = self
        self.delay = delay
        self.failure_rate = failure_rate

    def generate_content(self, **_kwargs: Any) -> SimpleNamespace:
        from app.core.schemas.evaluation import TurnEvaluation

        time.sleep(self.delay)
        if random.random() < self.failure_rate:
            raise APIError(429, {"error": {"message": "fake", "status": "RESOURCE_EXHAUSTED"}})
        return SimpleNamespace(parsed=TurnEvaluation(**EVALUATION), usage_metadata=None)


class ConnectionCounter:
    """Counts the pool's connections in use, and the most there have been."""

    def __init__(self, engine: Engine) -> None:
        self._lock = threading.Lock()
        self._in_use = 0
        self.most = 0
        event.listen(engine, "checkout", lambda *_args: self._change(1))
        event.listen(engine, "checkin", lambda *_args: self._change(-1))

    def _change(self, by: int) -> None:
        with self._lock:
            self._in_use += by
            self.most = max(self.most, self._in_use)

    def reset(self) -> None:
        with self._lock:
            self.most = self._in_use


class Reply(NamedTuple):
    status: int  # 0 if there was no reply
    seconds: float


def use_database(url: URL) -> Engine:
    """Point ``app`` at ``url`` and return its engine, refusing any other database."""
    local_db.checked_url(url.render_as_string(hide_password=False))
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    from app.database import engine

    if engine.url != url:
        raise local_db.UnsafeDatabaseURL("app was already connected to another database.")
    return engine


def add_answers(url: URL, count: int) -> list[dict[str, Any]]:
    """Save ``count`` unscored answers for a new student. Returns a task body for each."""
    from app.models import AppUser, CareerProfile, InterviewSession, InterviewTurn

    user_id, session_id = str(uuid.uuid4()), str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    dates = {"created_at": now, "updated_at": now}
    # Its own engine, so these connections are not counted as the worker's.
    engine = create_engine(url, poolclass=NullPool)
    with Session(engine) as db:
        db.add(AppUser(
            id=user_id, email=f"{user_id}@example.org", user_type="college_student", **dates
        ))
        db.flush()
        db.add(CareerProfile(user_id=user_id, target_job_title="Engineer", **dates))
        db.add(InterviewSession(
            id=session_id, user_id=user_id, session_type="behavioral", status="completed",
            session_plan={"session_type": "behavioral", "questions": [QUESTION]},
            started_at=now, created_at=now, completed_at=now,
        ))
        db.flush()
        db.add_all(
            InterviewTurn(
                session_id=session_id, turn_index=index, question=QUESTION, answer_text=ANSWER,
                answer_version=1, evaluation_status="pending", created_at=now,
            )
            for index in range(count)
        )
        db.commit()
    engine.dispose()
    return [
        {"session_id": session_id, "turn_index": index, "answer_version": 1}
        for index in range(count)
    ]


@contextmanager
def running_worker() -> Iterator[str]:
    """The worker's address, served by uvicorn on a free local port."""
    from app.worker import app

    # Only the summary is wanted, not two log lines for each task.
    logging.getLogger("app").setLevel(logging.CRITICAL)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise SystemExit("The worker did not start.")
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def send(url: str, tasks: list[dict[str, Any]], at_once: int) -> tuple[list[Reply], float]:
    """Deliver every task once, ``at_once`` at a time. Returns the replies and total seconds."""
    with httpx.Client(timeout=120) as client:

        def deliver(task: dict[str, Any]) -> Reply:
            start = time.monotonic()
            try:
                status = client.post(f"{url}/tasks/score", json=task).status_code
            except httpx.HTTPError:
                status = 0
            return Reply(status, time.monotonic() - start)

        start = time.monotonic()
        with ThreadPoolExecutor(at_once) as pool:
            replies = list(pool.map(deliver, tasks))
        return replies, time.monotonic() - start


def format_row(at_once: int, replies: list[Reply], seconds: float, most_connections: int) -> str:
    times = [reply.seconds for reply in replies]
    done = sum(reply.status == 200 for reply in replies)
    errors = Counter(reply.status or "no reply" for reply in replies if reply.status != 200)
    listed = ", ".join(f"{count} x {status}" for status, count in errors.items()) or "none"
    return (
        f"{at_once:>7}  {done / seconds:>8.1f}  {percentile(times, 50):>6.2f}  "
        f"{percentile(times, 95):>6.2f}  {max(times):>6.2f}  {most_connections:>11}  {listed}"
    )


HEADER = "at once  scored/s   p50 s   p95 s   max s  connections  errors"


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--at-once", type=int, nargs="+", default=[1, 5, 10, 20, 40])
    parser.add_argument("--tasks", type=int, default=100, help="tasks at each level")
    parser.add_argument("--delay", type=float, default=2.0, help="seconds each AI attempt takes")
    parser.add_argument("--failure-rate", type=float, default=0.05, help="of AI attempts, 0 to 1")
    options = parser.parse_args(arguments)

    try:
        server = local_db.database_url()
    except local_db.UnsafeDatabaseURL as error:
        raise SystemExit(str(error)) from None
    if problem := local_db.connection_problem(server):
        raise SystemExit(
            f"Cannot reach the test database ({problem}). Start it: {local_db.START_COMMAND}"
        )

    with local_db.temporary_database(server) as url:
        local_db.migrate(url)
        engine = use_database(url)
        from app.services import gemini_client

        # Set before the worker starts, so no real client is ever made.
        gemini_client._client = FakeProvider(options.delay, options.failure_rate)
        connections = ConnectionCounter(engine)
        print(f"{options.tasks} tasks a level, {options.delay}s an attempt, "
              f"{options.failure_rate:.0%} of attempts fail")
        print(HEADER)
        with running_worker() as worker_url:
            for at_once in options.at_once:
                tasks = add_answers(url, options.tasks)
                connections.reset()
                replies, seconds = send(worker_url, tasks, at_once)
                print(format_row(at_once, replies, seconds, connections.most), flush=True)
        engine.dispose()


if __name__ == "__main__":
    main()
