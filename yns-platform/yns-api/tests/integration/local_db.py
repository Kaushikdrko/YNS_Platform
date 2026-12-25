"""The throwaway local Postgres that database tests run against.

Start it, from ``yns-platform/``:

    docker compose -f docker-compose.test.yml up -d --wait

``python -m tests.integration.local_db`` exits 0 if it answers, 1 if it does not
and 2 if TEST_DATABASE_URL points somewhere tests must not go.
"""

import os
import socket
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

API_DIR = Path(__file__).resolve().parents[2]
# Run from yns-platform/.
START_COMMAND = "docker compose -f docker-compose.test.yml up -d --wait"
# Nothing listens on port 1, so anything that connects here fails at once.
UNREACHABLE = "postgresql+psycopg2://nobody:nothing@127.0.0.1:1/none"

_DEFAULT_URL = "postgresql+psycopg2://postgres:postgres@127.0.0.1:55432/postgres"
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
# Being on localhost is not enough: the Cloud SQL proxy listens there too.
_PORT = 55432


class UnsafeDatabaseURL(RuntimeError):
    pass


def checked_url(raw: str) -> URL:
    """``raw`` as a URL, refused unless it can only reach the test database."""
    url = make_url(raw)
    # A query string or these variables can send libpq to a different server.
    overridden = url.query or os.getenv("PGHOSTADDR") or os.getenv("PGSERVICE")
    if url.host not in _LOCAL_HOSTS or url.port != _PORT or overridden:
        # The URL itself is left out of the message: it may hold a password.
        raise UnsafeDatabaseURL(
            f"Database tests only run against localhost port {_PORT}, "
            "with no URL options, PGHOSTADDR or PGSERVICE."
        )
    return url


def database_url() -> URL:
    return checked_url(os.getenv("TEST_DATABASE_URL") or _DEFAULT_URL)


def connection_problem(url: URL) -> str | None:
    """Why the server cannot be reached, or None if its port answers."""
    try:
        with socket.create_connection((url.host, url.port), timeout=2):
            return None
    except OSError as error:
        return str(error)


def alembic_config(url: URL) -> Config:
    config = Config(str(API_DIR / "alembic.ini"))
    rendered = url.render_as_string(hide_password=False)
    config.set_main_option("sqlalchemy.url", rendered.replace("%", "%%"))
    return config


def migrate(url: URL) -> None:
    command.upgrade(alembic_config(url), "head")


@contextmanager
def temporary_database(server: URL):
    """A new, empty database, dropped afterwards."""
    name = f"yns_test_{uuid.uuid4().hex}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f"CREATE DATABASE {name}"))
        try:
            yield server.set(database=name)
        finally:
            with admin.connect() as connection:
                connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    finally:
        admin.dispose()


if __name__ == "__main__":
    try:
        problem = connection_problem(database_url())
    except UnsafeDatabaseURL as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    if problem:
        print(f"Cannot reach the test database: {problem}")
        sys.exit(1)
