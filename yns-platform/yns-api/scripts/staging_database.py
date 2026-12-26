"""What the staging database is doing, for the scaling tests (item 13).

scripts/staging_load.py uses this around each run. On its own it prints the numbers now:

    .venv/bin/python -m dotenv -f ~/.yns-staging.env run -- \\
        .venv/bin/python -m scripts.staging_database

With --wait, it first waits for the reports of the last run.

The API's connections are told apart by the name in its PGAPPNAME setting. The worker has
none, so its connections are the unnamed ones.
"""

import argparse
import asyncio
import os
import sys
import threading
import time
from collections.abc import Callable
from typing import Any, NamedTuple

from sqlalchemy import Connection, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from scripts.staging_seed import PROJECT, SeedError, check_target

API_NAME = "yns-api"
SECONDS_BETWEEN_SAMPLES = 1.0
SECONDS_BETWEEN_CHECKS = 5.0
# A task waits at most 160 s between attempts, so if no score and no report was saved for
# this long, the tasks are lost. Only the sweep, which the tests pause, would find it.
LOST_AFTER_SECONDS = 240.0

_OURS = (
    "usename = current_user AND datname = current_database() "
    "AND pid <> pg_backend_pid() AND application_name IN (:api, '')"
)
_COUNTS = text(f"""
    SELECT count(*) FILTER (WHERE {_OURS} AND application_name = :api) AS api,
           count(*) FILTER (WHERE {_OURS} AND application_name = '') AS worker,
           count(*) AS everyone,
           (SELECT count(*) FROM report_jobs WHERE status = 'pending') AS reports_waiting
    FROM pg_stat_activity WHERE datname IS NOT NULL
""")
_CLOSE = text(
    f"SELECT count(*) FILTER (WHERE pg_terminate_backend(pid)) FROM pg_stat_activity WHERE {_OURS} AND state = 'idle'"
)
# What a finished interview still needs. Too slow to count every second.
_UNFINISHED = text("""
    SELECT (SELECT count(*) FROM report_jobs WHERE status = 'pending')
         + (SELECT count(*) FROM report_jobs j JOIN interview_turns t ON t.session_id = j.session_id
            WHERE j.status = 'pending' AND t.evaluation_status = 'pending')
""")

_FAILED = text("SELECT count(*) FROM report_jobs WHERE status = 'failed'")


class Counts(NamedTuple):
    api: int
    worker: int
    everyone: int  # with this script's own, which takes a place too
    reports_waiting: int


def connect(url: URL) -> Connection:
    """One connection, kept open: once the database is full, a new one would be refused."""
    engine = create_engine(
        url, poolclass=NullPool, isolation_level="AUTOCOMMIT",
        connect_args={
            "application_name": "staging-watch", "connect_timeout": 30,
            # A blocked query runs in a thread, which would hold up Ctrl+C and the turn-off.
            "options": "-c statement_timeout=60000",
        },
    )
    return engine.connect()


def connect_to_staging() -> Connection:
    return connect(check_target(PROJECT, os.getenv("DATABASE_URL", "")))


def count(connection: Connection) -> Counts:
    return Counts(*connection.execute(_COUNTS, {"api": API_NAME}).one())


def unfinished(connection: Connection) -> int:
    return connection.execute(_UNFINISHED).scalar_one()


def wait_for_reports(
    connection: Connection, say: Callable[[str], Any] = print,
    *, pause: float = SECONDS_BETWEEN_CHECKS, lost_after: float = LOST_AFTER_SECONDS,
) -> int:
    """Wait until the last run's reports are written. Returns how many never will be."""
    left = unfinished(connection)
    changed = time.monotonic()
    if left:
        say(f"Waiting for {left} scores and reports of an earlier run")
    while left and time.monotonic() - changed < lost_after:
        time.sleep(pause)
        now = unfinished(connection)
        if now != left:
            left, changed = now, time.monotonic()
    return count(connection).reports_waiting if left else 0


class Idled(NamedTuple):
    seconds: float
    api: int
    worker: int
    gone: bool


async def wait_until_idle(
    connection: Connection, at_least: float, at_most: float, *, api_too: bool,
    pause: float = SECONDS_BETWEEN_CHECKS,
) -> Idled:
    """Wait ``at_least`` seconds, then until the worker (and the API) hold no connection.

    An instance that did any work keeps connections in its pool until Cloud Run stops it,
    so none left means that those instances are gone. Don't close them before this.
    Async, because Ctrl+C can't stop a thread, and this lasts 16 minutes or more.
    """
    start = time.monotonic()
    while True:
        # Also keeps this connection in use, so that the tunnel doesn't drop it.
        counts = await asyncio.to_thread(count, connection)
        waited = time.monotonic() - start
        gone = not counts.worker and not (api_too and counts.api)
        if (gone and waited >= at_least) or waited >= at_most:
            return Idled(waited, counts.api, counts.worker, gone)
        await asyncio.sleep(pause)


def close_app_connections(connection: Connection) -> int:
    """Close what the API and the worker hold, so that every run starts from none.

    An instance of an older revision can keep its pool for 15 minutes. The app checks a
    connection before using it, so one that is closed while idle is only replaced.
    """
    closed = connection.execute(_CLOSE, {"api": API_NAME}).scalar_one()
    # Postgres ends them a moment later.
    deadline = time.monotonic() + 5
    while any(count(connection)[:2]) and time.monotonic() < deadline:
        time.sleep(0.1)
    return closed


class Watcher:
    """Counts every second, in a thread of its own."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self.samples: list[tuple[float, Counts]] = []
        self.failure = ""

    def __enter__(self) -> "Watcher":
        self._start = time.monotonic()
        self._thread.start()
        return self

    def __exit__(self, *_error: Any) -> None:
        self._stop.set()
        self._thread.join(timeout=10)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                counts = count(self._connection)
            except SQLAlchemyError as error:
                # Only the type. The load goes on, and the report says so.
                self.failure = type(error).__name__
                return
            self.samples.append((time.monotonic() - self._start, counts))
            self._stop.wait(SECONDS_BETWEEN_SAMPLES)

    def summary(self) -> dict[str, Any]:
        def most(name: str) -> int | None:
            return max((getattr(counts, name) for _, counts in self.samples), default=None)

        return {
            "failure": self.failure,
            "most_connections": {name: most(name) for name in ("api", "worker", "everyone")},
            "most_reports_waiting": most("reports_waiting"),
            "columns": ["second", *Counts._fields],
            "samples": [[round(at, 1), *counts] for at, counts in self.samples],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--wait", action="store_true", help="first wait for the last run's reports")
    options = parser.parse_args()
    try:
        with connect_to_staging() as connection:
            if options.wait:
                wait_for_reports(connection)
            limits = {
                name: int(connection.execute(text("SELECT current_setting(:name)"), {"name": name}).scalar_one())
                for name in ("max_connections", "superuser_reserved_connections")
            }
            counts = count(connection)
            failed = connection.execute(_FAILED).scalar_one()
    except SeedError as error:
        sys.exit(str(error))
    except SQLAlchemyError as error:
        sys.exit(f"Could not read the database ({type(error).__name__}). Is the tunnel in Terminal B running?")
    print(f"Connections allowed: {limits['max_connections']}, {limits['superuser_reserved_connections']} of them reserved")
    print(f"Open now: {counts.api} API, {counts.worker} worker, {counts.everyone} in all")
    print(f"Reports waiting: {counts.reports_waiting}. Failed for good, in all sessions: {failed}")


if __name__ == "__main__":
    main()
