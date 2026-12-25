"""Shared pytest setup.

``app.config`` reads the environment at import time and ``app.database`` refuses
to import without DATABASE_URL, so these values have to be in place before any
``app.*`` module is imported. DATABASE_URL is always replaced with an address
nothing listens on: one exported in the shell could be staging. Tests of the API
override the ``get_db`` dependency. Tests that need a real database use the ``database`` fixture below,
which never reads DATABASE_URL.
"""

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from tests.integration import local_db

os.environ["DATABASE_URL"] = local_db.UNREACHABLE
os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
os.environ.setdefault("FRONTEND_URL", "http://localhost:3000")


@pytest.fixture
def empty_database():
    """URL of a new, empty database on the local test server."""
    try:
        server = local_db.database_url()
    except local_db.UnsafeDatabaseURL as error:
        pytest.fail(str(error))
    problem = local_db.connection_problem(server)
    if problem:
        message = f"Cannot reach the test database ({problem}). Start it: {local_db.START_COMMAND}"
        # Set by scripts/check.sh once it has seen the database up.
        if os.getenv("REQUIRE_TEST_DATABASE"):
            pytest.fail(message)
        pytest.skip(message)
    with local_db.temporary_database(server) as url:
        yield url


@pytest.fixture
def database(empty_database):
    """Engine for a clean, migrated database.

    Every checkout opens its own connection, so threads can run real concurrent
    transactions against it.
    """
    local_db.migrate(empty_database)
    engine = create_engine(empty_database, poolclass=NullPool)
    yield engine
    engine.dispose()
