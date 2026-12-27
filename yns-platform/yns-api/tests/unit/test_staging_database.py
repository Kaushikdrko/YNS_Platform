"""Counting and closing connections, against the local test Postgres."""

import asyncio
import time

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from scripts import staging_database, staging_seed


@pytest.fixture
def app_connections(database, empty_database):
    """One connection named as the API's and two unnamed ones, as the worker's."""
    engines = [
        create_engine(empty_database, poolclass=NullPool, connect_args={"application_name": name})
        for name in ("yns-api", "", "")
    ]
    opened = [engine.connect() for engine in engines]
    yield opened
    for connection in opened:
        connection.invalidate()


def test_connections_are_counted_and_closed(app_connections, empty_database):
    with staging_database.connect(empty_database) as watching:
        counts = staging_database.count(watching)
        assert (counts.api, counts.worker, counts.reports_waiting) == (1, 2, 0)
        assert counts.everyone >= 4  # its own too
        assert staging_database.unfinished(watching) == 0
        assert watching.execute(text("SHOW statement_timeout")).scalar_one() == "1min"

        assert staging_database.close_app_connections(watching) == 3
        assert staging_database.count(watching)[:2] == (0, 0)


def test_the_watcher_samples_and_a_lost_connection_only_ends_it(empty_database, database):
    connection = staging_database.connect(empty_database)
    with staging_database.Watcher(connection) as watcher:
        time.sleep(0.3)
    assert watcher.summary()["samples"][0][0] < 1 and not watcher.failure

    with database.begin() as other:
        other.execute(text(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name = 'staging-watch'"
        ))
    with staging_database.Watcher(connection) as watcher:
        time.sleep(0.3)
    assert watcher.failure and watcher.summary()["most_connections"]["api"] is None
    connection.invalidate()


def _unfinished(monkeypatch, numbers):
    left = list(numbers)
    monkeypatch.setattr(
        staging_database, "unfinished", lambda _connection: left.pop(0) if len(left) > 1 else left[0]
    )
    monkeypatch.setattr(staging_database, "count", lambda _connection: staging_database.Counts(0, 0, 0, 2))


def test_a_run_waits_for_earlier_work_but_not_for_lost_work(monkeypatch):
    _unfinished(monkeypatch, [5, 3, 0])
    assert staging_database.wait_for_reports(None, lambda _line: None, pause=0) == 0
    _unfinished(monkeypatch, [9, 6])
    assert staging_database.wait_for_reports(None, lambda _line: None, pause=0.01, lost_after=0.05) == 2


def _open(monkeypatch, *pairs):
    left = [staging_database.Counts(api, worker, 9, 0) for api, worker in pairs]
    monkeypatch.setattr(
        staging_database, "count", lambda _connection: left.pop(0) if len(left) > 1 else left[0]
    )


def test_a_start_from_zero_waits_until_the_instances_let_go(monkeypatch):
    def wait(at_least=0.0, at_most=30.0, api_too=False):
        return asyncio.run(
            staging_database.wait_until_idle(None, at_least, at_most, api_too=api_too, pause=0.001)
        )

    _open(monkeypatch, (2, 3), (2, 1), (2, 0), (0, 0))
    assert wait()[1:] == (2, 0, True)  # warm API instances may stay
    _open(monkeypatch, (2, 3), (2, 0), (0, 0))
    assert wait(api_too=True)[1:] == (0, 0, True)
    _open(monkeypatch, (0, 0))
    assert wait(at_least=0.05).seconds >= 0.05  # an instance that did nothing holds none
    _open(monkeypatch, (0, 1))
    assert wait(at_most=0.05)[1:] == (0, 1, False)


def test_an_instance_that_stops_is_seen(app_connections, empty_database):
    with staging_database.connect(empty_database) as watching:
        assert asyncio.run(staging_database.wait_until_idle(watching, 0, 0, api_too=True))[1:] == (1, 2, False)
        for connection in app_connections:
            connection.invalidate()
        assert asyncio.run(staging_database.wait_until_idle(watching, 0, 5, api_too=True, pause=0.05)).gone


def test_ctrl_c_ends_the_wait_at_once(monkeypatch):
    _open(monkeypatch, (0, 1))

    async def cancelled():
        waiting = asyncio.create_task(staging_database.wait_until_idle(None, 960, 1560, api_too=False))
        await asyncio.sleep(0.05)
        waiting.cancel()
        await waiting

    began = time.monotonic()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(cancelled())
    assert time.monotonic() - began < 5


def test_only_the_staging_tunnel_is_watched(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://u:secret@127.0.0.1:5434/db")
    with pytest.raises(staging_seed.SeedError) as refused:
        staging_database.connect_to_staging()
    assert "secret" not in str(refused.value)


def test_the_numbers_are_printed_after_the_wait(database, empty_database, monkeypatch, capsys):
    monkeypatch.setattr(staging_database, "connect_to_staging", lambda: staging_database.connect(empty_database))
    waited = []
    monkeypatch.setattr(staging_database, "wait_for_reports", waited.append)
    monkeypatch.setattr("sys.argv", ["staging_database", "--wait"])
    staging_database.main()
    assert len(waited) == 1
    assert "Reports waiting: 0. Failed for good, in all sessions: 0" in capsys.readouterr().out
