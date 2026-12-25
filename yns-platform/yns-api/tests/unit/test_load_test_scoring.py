"""The parts of the scoring load test that need no database."""

import os
import threading

import pytest
from sqlalchemy import create_engine, make_url
from sqlalchemy.pool import QueuePool

from scripts import load_test_scoring as load_test
from tests.integration import local_db


@pytest.mark.parametrize(
    "address",
    [
        "postgresql+psycopg2://user:SECRET@10.0.0.5:55432/yns",
        "postgresql+psycopg2://user:SECRET@db.example.org:5432/yns",
        # The Cloud SQL proxy listens on localhost too.
        "postgresql+psycopg2://user:SECRET@127.0.0.1:5432/yns",
        "postgresql+psycopg2://user:SECRET@localhost:55432/yns?host=10.0.0.5",
    ],
)
def test_only_the_local_test_database_is_accepted(monkeypatch, address):
    monkeypatch.setenv("TEST_DATABASE_URL", address)
    monkeypatch.setattr(local_db, "temporary_database", lambda _url: pytest.fail("connected"))
    monkeypatch.setattr(local_db, "connection_problem", lambda _url: pytest.fail("connected"))
    before = os.environ["DATABASE_URL"]

    with pytest.raises(SystemExit) as stopped:
        load_test.main([])
    with pytest.raises(local_db.UnsafeDatabaseURL):
        load_test.use_database(make_url(address))

    assert "SECRET" not in str(stopped.value)
    assert os.environ["DATABASE_URL"] == before


def test_an_app_connected_to_another_database_is_refused(monkeypatch):
    # The tests' own app points at an address nothing listens on.
    monkeypatch.setenv("DATABASE_URL", os.environ["DATABASE_URL"])
    with pytest.raises(local_db.UnsafeDatabaseURL):
        load_test.use_database(local_db.checked_url(local_db._DEFAULT_URL))


def test_the_most_connections_in_use_are_counted():
    engine = create_engine("sqlite://", poolclass=QueuePool)
    counter = load_test.ConnectionCounter(engine)

    with engine.connect(), engine.connect():
        pass
    assert counter.most == 2
    counter.reset()
    with engine.connect():
        pass
    assert counter.most == 1


def test_the_fake_provider_fails_as_often_as_asked():
    reply = load_test.FakeProvider(0, 0).generate_content()
    assert reply.parsed.overall == 3

    with pytest.raises(load_test.APIError) as error:
        load_test.FakeProvider(0, 1).generate_content()
    assert error.value.code == 429


def test_a_level_reports_speed_and_errors():
    replies = [load_test.Reply(200, 1.0)] * 18 + [load_test.Reply(503, 9.0), load_test.Reply(0, 2.0)]

    row = load_test.format_row(5, replies, 6.0, 4).split()

    assert row[:6] == ["5", "3.0", "1.00", "2.00", "9.00", "4"]
    assert " ".join(row[6:]) == "1 x 503, 1 x no reply"


def test_no_more_tasks_are_sent_at_once_than_asked(monkeypatch):
    lock, active, most = threading.Lock(), 0, 0

    def post(_client, _url, json):
        nonlocal active, most
        with lock:
            active += 1
            most = max(most, active)
        load_test.time.sleep(0.01)
        with lock:
            active -= 1
        return load_test.httpx.Response(200)

    monkeypatch.setattr(load_test.httpx.Client, "post", post)

    replies, seconds = load_test.send("http://worker.test", [{}] * 12, 3)

    assert len(replies) == 12 and seconds > 0
    assert most == 3
