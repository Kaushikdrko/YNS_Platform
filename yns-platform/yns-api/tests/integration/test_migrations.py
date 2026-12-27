"""The migrations build the schema, and the SQLAlchemy models agree with it."""

import re

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, UniqueConstraint, create_engine, inspect, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app import models  # noqa: F401  (registers every table on Base)
from app.database import Base
from tests.integration.local_db import (
    API_DIR,
    UNREACHABLE,
    alembic_config,
    migrate,
)

pytestmark = pytest.mark.database

BASELINE_SQL = API_DIR / "migrations" / "versions" / "0001_baseline.sql"


def version(engine) -> str:
    with engine.connect() as connection:
        return connection.execute(text("select version_num from alembic_version")).scalar_one()


def head() -> str:
    """The newest revision in the migrations folder."""
    config = alembic_config(make_url(UNREACHABLE))
    return ScriptDirectory.from_config(config).get_current_head()


def test_an_empty_database_builds_from_the_migrations(database):
    assert set(inspect(database).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
    assert version(database) == head()


def test_an_existing_database_is_stamped_not_rebuilt(empty_database):
    engine = create_engine(empty_database)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(BASELINE_SQL.read_text())

        # Running the baseline over existing tables fails and changes nothing.
        with pytest.raises(ProgrammingError, match="already exists"):
            migrate(empty_database)
        assert "alembic_version" not in inspect(engine).get_table_names()

        command.stamp(alembic_config(empty_database), "0001")
        assert version(engine) == "0001"
        migrate(empty_database)
        assert version(engine) == head()
    finally:
        engine.dispose()


def test_existing_turns_get_a_version_and_a_status(empty_database):
    config = alembic_config(empty_database)
    command.upgrade(config, "0001")
    engine = create_engine(empty_database)
    # turn index: (answer, evaluation, expected status)
    turns = {
        0: ("An answer", '{"overall": 3}', "scored"),
        1: ("An answer", None, "pending"),
        2: ("An answer", "null", "pending"),  # JSON null, which the old code wrote
        3: ("", "null", "not_needed"),
        4: (None, None, "not_needed"),
        5: (" \n", None, "not_needed"),
    }
    try:
        add_session_with_a_turn(engine)
        with engine.begin() as connection:
            connection.execute(text("delete from interview_turns"))
            for index, (answer, evaluation, _status) in turns.items():
                connection.execute(
                    text(
                        "insert into interview_turns "
                        "(session_id, turn_index, question, answer_text, evaluation) "
                        "values (:session, :index, '{}', :answer, cast(:evaluation as jsonb))"
                    ),
                    {
                        "session": SESSION_ID,
                        "index": index,
                        "answer": answer,
                        "evaluation": evaluation,
                    },
                )

        def content():
            with engine.connect() as connection:
                return connection.execute(text(
                    "select turn_index, answer_text, evaluation::text "
                    "from interview_turns order by turn_index"
                )).all()

        before = content()
        assert len(before) == len(turns)

        migrate(empty_database)
        assert content() == before

        with engine.connect() as connection:
            rows = connection.execute(text(
                "select turn_index, evaluation_status, answer_version from interview_turns"
            )).all()
        assert {index: status for index, status, _version in rows} == {
            index: status for index, (_answer, _evaluation, status) in turns.items()
        }
        assert {version for _index, _status, version in rows} == {1}

        # Going back keeps the answers and evaluations.
        command.downgrade(config, "0001")
        assert content() == before
    finally:
        engine.dispose()


def type_name(column_type) -> str:
    name = column_type.compile(dialect=postgresql.dialect())
    # An unbounded VARCHAR behaves like TEXT in Postgres.
    return re.sub(r"^VARCHAR(?=$|\[)", "TEXT", name)


def test_columns_match(database):
    inspector = inspect(database)

    for table in Base.metadata.sorted_tables:
        in_database = {
            c["name"]: (type_name(c["type"]), c["nullable"]) for c in inspector.get_columns(table.name)
        }
        in_model = {c.name: (type_name(c.type), c.nullable) for c in table.columns}
        assert in_model == in_database, table.name


def test_server_defaults_the_models_rely_on_exist(database):
    inspector = inspect(database)

    for table in Base.metadata.sorted_tables:
        defaults = {c["name"]: c["default"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.server_default is not None:
                assert defaults[column.name] is not None, f"{table.name}.{column.name}"


def test_keys_and_constraints_match(database):
    inspector = inspect(database)

    for table in Base.metadata.sorted_tables:
        name = table.name
        primary = inspector.get_pk_constraint(name)["constrained_columns"]
        assert [c.name for c in table.primary_key] == primary, name

        unique = {tuple(u["column_names"]) for u in inspector.get_unique_constraints(name)}
        for constraint in table.constraints:
            if isinstance(constraint, UniqueConstraint):
                assert tuple(c.name for c in constraint.columns) in unique, name

        foreign = {
            (tuple(f["constrained_columns"]), f["referred_table"], tuple(f["referred_columns"])): f
            for f in inspector.get_foreign_keys(name)
        }
        for constraint in table.foreign_key_constraints:
            key = (
                tuple(c.name for c in constraint.columns),
                constraint.referred_table.name,
                tuple(e.column.name for e in constraint.elements),
            )
            assert key in foreign, f"{name}: {key}"
            if constraint.ondelete:
                assert foreign[key]["options"].get("ondelete") == constraint.ondelete, name

        checks = {c["name"] for c in inspector.get_check_constraints(name)}
        declared = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        assert declared <= checks, name


def test_indexes_the_models_declare_exist(database):
    inspector = inspect(database)
    missing = set()

    for table in Base.metadata.sorted_tables:
        indexed = [tuple(i["column_names"]) for i in inspector.get_indexes(table.name)]
        indexed.append(tuple(inspector.get_pk_constraint(table.name)["constrained_columns"]))
        for index in table.indexes:
            wanted = tuple(c.name for c in index.columns)
            if not any(columns[: len(wanted)] == wanted for columns in indexed):
                missing.add((table.name, wanted))

    assert missing == set()


HISTORY_INDEX = (
    "CREATE INDEX interview_sessions_history_idx ON public.interview_sessions USING btree "
    "(user_id, created_at DESC, id DESC) WHERE (status = 'completed'::text)"
)
TURN_SESSION_INDEX = (
    "CREATE INDEX interview_turns_session_id_idx ON public.interview_turns USING btree (session_id)"
)


ANSWERED_INDEX = (
    "CREATE INDEX interview_turns_answered_idx ON public.interview_turns USING btree "
    "(session_id, created_at) WHERE (NULLIF(btrim(answer_text), ''::text) IS NOT NULL)"
)


def test_the_indexes_change_at_their_own_revisions(empty_database):
    config = alembic_config(empty_database)
    engine = create_engine(empty_database)
    expected = {
        "0010": {TURN_SESSION_INDEX},
        "0011": {TURN_SESSION_INDEX, HISTORY_INDEX},
        "0012": {HISTORY_INDEX},
        "0013": {HISTORY_INDEX, ANSWERED_INDEX},
    }

    def present() -> set[str]:
        with engine.connect() as connection:
            return set(connection.execute(text(
                "select indexdef from pg_indexes where indexname in "
                "('interview_sessions_history_idx', 'interview_turns_session_id_idx', "
                "'interview_turns_answered_idx')"
            )).scalars())

    try:
        for revision in ("0010", "0011", "0012", "0013"):
            command.upgrade(config, revision)
            assert present() == expected[revision], f"up to {revision}"
        for revision in ("0012", "0011", "0010"):
            command.downgrade(config, revision)
            assert present() == expected[revision], f"down to {revision}"
        command.upgrade(config, "0013")
        assert present() == expected["0013"]
    finally:
        engine.dispose()


# The models declare neither of the next two, so only these tests cover them.

USER_ID = "00000000-0000-0000-0000-000000000001"
SESSION_ID = "00000000-0000-0000-0000-000000000002"
ADD_TURN = text(
    "insert into interview_turns (session_id, turn_index, question) "
    f"values ('{SESSION_ID}', 0, '{{}}')"
)


def add_session_with_a_turn(engine) -> None:
    with engine.begin() as connection:
        connection.execute(text(
            "insert into app_users (id, email, user_type) "
            f"values ('{USER_ID}', 'maya@example.org', 'high_school')"
        ))
        connection.execute(text(
            "insert into interview_sessions (id, user_id, session_type, session_plan) "
            f"values ('{SESSION_ID}', '{USER_ID}', 'behavioral', '{{}}')"
        ))
        connection.execute(ADD_TURN)


def test_a_session_cannot_have_two_turns_with_the_same_index(database):
    add_session_with_a_turn(database)

    with pytest.raises(IntegrityError, match="interview_turns_session_id_turn_index_key"):
        with database.begin() as connection:
            connection.execute(ADD_TURN)


def test_deleting_a_user_removes_their_sessions_and_turns(database):
    add_session_with_a_turn(database)

    with database.begin() as connection:
        connection.execute(text(f"delete from app_users where id = '{USER_ID}'"))

    with database.connect() as connection:
        for table in ("interview_sessions", "interview_turns"):
            assert connection.execute(text(f"select count(*) from {table}")).scalar_one() == 0, table
