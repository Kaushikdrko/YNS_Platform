"""Rules that keep migrations and database tests away from real databases.

None of these need a database.
"""

import os
import subprocess
import sys

import pytest

from tests.integration.local_db import (
    API_DIR,
    UNREACHABLE,
    UnsafeDatabaseURL,
    checked_url,
)

# DATABASE_URL is always set to UNREACHABLE below, so that a regression here
# cannot fall through to the value in .env.


def alembic(*arguments: str, **extra_env: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "MIGRATION_DATABASE_URL"}
    env.update(DATABASE_URL=UNREACHABLE, **extra_env)
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=API_DIR, env=env, capture_output=True, text=True, timeout=60,
    )


@pytest.mark.parametrize(
    "arguments",
    [("upgrade", "head"), ("upgrade", "head", "--sql"), ("stamp", "0001"), ("current",)],
)
def test_migrations_never_fall_back_to_database_url(arguments):
    result = alembic(*arguments)

    assert result.returncode != 0
    assert "Set MIGRATION_DATABASE_URL" in result.stderr


def test_the_baseline_renders_as_sql_without_a_connection():
    result = alembic("upgrade", "head", "--sql", MIGRATION_DATABASE_URL=UNREACHABLE)

    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE public.app_users" in result.stdout
    assert "CREATE TABLE public.speech_transcription_jobs" in result.stdout
    assert "INSERT INTO alembic_version" in result.stdout


def test_the_baseline_cannot_be_downgraded():
    result = alembic("downgrade", "0001:base", "--sql", MIGRATION_DATABASE_URL=UNREACHABLE)

    assert result.returncode != 0
    assert "Undoing the baseline would drop every table." in result.stderr
    assert "DROP TABLE public" not in result.stdout


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:p@db.example.com:55432/postgres",
        "postgresql://u:p@10.0.0.5:55432/postgres",
        "postgresql://u:p@127.0.0.1:5433/yns_interview",  # the Cloud SQL proxy
        "postgresql://u:p@127.0.0.1/postgres",
        "postgresql:///postgres",
        "postgresql://u:p@127.0.0.1:55432/postgres?host=db.example.com",
    ],
)
def test_database_tests_refuse_other_servers(url, monkeypatch):
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    monkeypatch.delenv("PGSERVICE", raising=False)

    with pytest.raises(UnsafeDatabaseURL):
        checked_url(url)


@pytest.mark.parametrize("variable", ["PGHOSTADDR", "PGSERVICE"])
def test_database_tests_refuse_libpq_redirects(variable, monkeypatch):
    monkeypatch.setenv(variable, "elsewhere")

    with pytest.raises(UnsafeDatabaseURL):
        checked_url("postgresql://u:p@127.0.0.1:55432/postgres")


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_database_tests_accept_the_local_test_server(host, monkeypatch):
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    monkeypatch.delenv("PGSERVICE", raising=False)

    assert checked_url(f"postgresql://u:p@{host}:55432/postgres").host == host
