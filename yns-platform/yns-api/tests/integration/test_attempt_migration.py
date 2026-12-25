"""Verify the additive migration on local PostgreSQL."""

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from tests.integration.local_db import alembic_config
from tests.integration.test_migrations import add_session_with_a_turn

pytestmark = pytest.mark.database

ADD_ATTEMPT = text(
    "insert into interview_attempts (turn_id, answer_text) "
    "select id, 'I moved three signs.' from interview_turns"
)


def saved_turn(engine):
    with engine.connect() as connection:
        return connection.execute(text(
            "select id, session_id, answer_text, answer_version, evaluation_status from interview_turns"
        )).one()


def test_attempt_migration_keeps_older_turns_and_enforces_one_revision(empty_database):
    config = alembic_config(empty_database)
    command.upgrade(config, "0006")
    engine = create_engine(empty_database)
    try:
        add_session_with_a_turn(engine)
        with engine.begin() as connection:
            connection.execute(text("update interview_turns set answer_text = 'I moved the signs.'"))
        original = saved_turn(engine)

        command.upgrade(config, "0007")
        assert saved_turn(engine) == original
        with engine.begin() as connection:
            connection.execute(ADD_ATTEMPT)
            assert connection.execute(text(
                "select evaluation_status, scoring_claimed_at from interview_attempts"
            )).one() == ("pending", None)
        with pytest.raises(IntegrityError, match="interview_attempts_turn_id_key"):
            with engine.begin() as connection:
                connection.execute(ADD_ATTEMPT)

        command.downgrade(config, "0006")
        assert not inspect(engine).has_table("interview_attempts")
        assert saved_turn(engine) == original
    finally:
        engine.dispose()


def test_deleting_the_student_cascades_from_turn_to_attempt(database):
    add_session_with_a_turn(database)
    with database.begin() as connection:
        connection.execute(ADD_ATTEMPT)
        assert connection.execute(text("select count(*) from interview_attempts")).scalar_one() == 1
        connection.execute(text("delete from app_users"))
        assert connection.execute(text("select count(*) from interview_attempts")).scalar_one() == 0
