"""Champion Dashboard SQL against a real PostgreSQL.

Runs against a clean, migrated database from the ``database`` fixture, and is
skipped when the local test database is not running (see ``local_db.py``).
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import bindparam, event, text
from sqlalchemy.orm import Session

from app.api.champion import domain, service

pytestmark = pytest.mark.database

NOW = datetime.now(timezone.utc)
PLAN = json.dumps({"session_type": "behavioral", "target_minutes": 20, "questions": []})
QUESTION = json.dumps({"id": "q", "category": "behavioral", "difficulty": "warmup", "text": "?"})

def add_student(conn, name, *, user_type="high_school", grade=None,
                questions=0, interviews=0, seconds=0, days_ago=2):
    user_id = conn.execute(
        text("insert into app_users (id, email, name, user_type) "
             "values (gen_random_uuid(), :e, :n, :t) returning id"),
        {"e": f"{name.lower().replace(' ', '.')}@example.org", "n": name, "t": user_type},
    ).scalar_one()

    if grade:
        conn.execute(
            text("insert into career_profiles (user_id, grade_level) values (:u, :g)"),
            {"u": user_id, "g": grade},
        )

    for i in range(interviews):
        completed = NOW - timedelta(days=days_ago, hours=i)
        started = completed - timedelta(seconds=seconds // max(interviews, 1))
        session_id = conn.execute(
            text("insert into interview_sessions "
                 "(user_id, session_type, status, session_plan, started_at, completed_at) "
                 "values (:u, 'behavioral', 'completed', cast(:p as jsonb), :s, :c) returning id"),
            {"u": user_id, "p": PLAN, "s": started, "c": completed},
        ).scalar_one()
        if i == 0 and questions:
            conn.execute(
                text("insert into interview_turns (session_id, turn_index, question, answer_text, created_at) "
                     "select :sid, g, cast(:q as jsonb), 'answer', :ts from generate_series(0, :n - 1) g"),
                {"sid": session_id, "q": QUESTION, "ts": completed, "n": questions},
            )
    return str(user_id)


@pytest.fixture
def db(database):
    with database.connect() as connection, Session(bind=connection) as session:
        add_student(connection, "Aaliyah Thompson", grade="11th Grade",
                    questions=186, interviews=6, seconds=4 * 3600 + 12 * 60)
        add_student(connection, "Brandon Lee", user_type="college_student",
                    questions=142, interviews=4, seconds=3 * 3600 + 28 * 60)
        add_student(connection, "Marcus Webb", user_type="college_student",
                    questions=64, interviews=2, seconds=3100, days_ago=200)
        add_student(connection, "Noah Bennett", grade="9th Grade")
        yield session


def names(result):
    return [student.full_name for student in result.students]


def query(db, **overrides):
    params = dict(search=None, status="all", range_key="30d",
                  sort_by="fullName", sort_order="asc", page=1, page_size=25)
    params.update(overrides)
    return service.list_students(db, **params)


def test_aggregates_match_the_underlying_rows(db):
    aaliyah = next(s for s in query(db).students if s.full_name == "Aaliyah Thompson")
    assert aaliyah.questions_answered == 186
    assert aaliyah.interviews_completed == 6
    assert aaliyah.practice_time_seconds == 4 * 3600 + 12 * 60


def test_students_without_activity_are_still_listed(db):
    assert "Noah Bennett" in names(query(db))


def test_default_sort_is_name_ascending(db):
    assert names(query(db)) == sorted(names(query(db)))


SORT_VALUES = {
    "fullName": lambda s: s.full_name,
    "questionsAnswered": lambda s: s.questions_answered,
    "interviewsCompleted": lambda s: s.interviews_completed,
    "practiceTime": lambda s: s.practice_time_seconds,
}


@pytest.mark.parametrize("sort_by", sorted(SORT_VALUES))
def test_every_column_is_sortable_in_both_directions(db, sort_by):
    read = SORT_VALUES[sort_by]
    ascending = [read(s) for s in query(db, sort_by=sort_by, sort_order="asc").students]
    descending = [read(s) for s in query(db, sort_by=sort_by, sort_order="desc").students]

    assert ascending == sorted(ascending)
    assert descending == sorted(descending, reverse=True)


def test_ties_keep_a_stable_order_so_pages_do_not_shuffle(db):
    # Marcus and Noah both score zero inside the 30-day window. The id tiebreaker
    # means their relative order is identical whichever direction is requested,
    # which is what keeps pagination from repeating or dropping rows.
    ascending = names(query(db, sort_by="questionsAnswered", sort_order="asc"))
    descending = names(query(db, sort_by="questionsAnswered", sort_order="desc"))
    tied = {"Marcus Webb", "Noah Bennett"}

    assert [n for n in ascending if n in tied] == [n for n in descending if n in tied]


def test_name_sort_reverses_exactly(db):
    ascending = names(query(db, sort_by="fullName", sort_order="asc"))
    descending = names(query(db, sort_by="fullName", sort_order="desc"))
    assert ascending == list(reversed(descending))


def test_search_matches_part_of_a_name(db):
    assert names(query(db, search="thom")) == ["Aaliyah Thompson"]


def test_search_is_case_insensitive(db):
    assert names(query(db, search="AALIYAH")) == ["Aaliyah Thompson"]


def test_search_wildcards_are_treated_literally(db):
    assert query(db, search="%").total_count == 0
    assert query(db, search="_").total_count == 0


def test_activity_filters_partition_the_roster(db):
    assert names(query(db, status="active")) == ["Aaliyah Thompson", "Brandon Lee"]
    assert names(query(db, status="inactive")) == ["Marcus Webb"]
    assert names(query(db, status="never_started")) == ["Noah Bennett"]
    assert query(db, status="all").total_count == 4


def test_widening_the_range_reclassifies_stale_activity(db):
    assert "Marcus Webb" in names(query(db, status="active", range_key="all_time"))
    # No amount of widening turns an empty account into an active one.
    assert names(query(db, status="never_started", range_key="all_time")) == ["Noah Bennett"]


def test_narrowing_the_range_zeroes_out_stale_totals(db):
    marcus = next(s for s in query(db, range_key="7d").students if s.full_name == "Marcus Webb")
    assert marcus.questions_answered == 0
    assert marcus.practice_time_seconds == 0


def test_pagination_reports_a_stable_total(db):
    page_one = query(db, page=1, page_size=2)
    page_two = query(db, page=2, page_size=2)
    assert page_one.total_count == page_two.total_count == 4
    assert page_one.total_pages == 2
    assert set(names(page_one)).isdisjoint(names(page_two))


def test_a_page_past_the_end_still_reports_the_total(db):
    result = query(db, page=50, page_size=2)
    assert result.students == []
    assert result.total_count == 4


def test_details_include_the_profile_and_omit_unstored_fields(db):
    student_id = next(s.id for s in query(db).students if s.full_name == "Aaliyah Thompson")
    details = service.get_student_details(db, student_id, range_key="30d")
    assert details.grade_or_year == "11th Grade"
    assert details.student_type == "High School Student"
    assert details.email == "aaliyah.thompson@example.org"
    assert details.school is None
    assert details.phone is None


def test_details_for_an_unknown_student_are_none(db):
    assert service.get_student_details(
        db, "00000000-0000-0000-0000-000000000000", range_key="30d"
    ) is None


# The list and details SQL as it was before the index of migration 0013, frozen
# here. It reads the answers from the table, so it is the reference for what an
# index-only scan must return.
REFERENCE_CTE = """
WITH students AS (
    SELECT u.id, COALESCE(NULLIF(BTRIM(u.name), ''), u.email) AS full_name, u.email, u.user_type
    FROM app_users u
    WHERE u.user_type IN :student_user_types
      AND (CAST(:student_id AS uuid) IS NULL OR u.id = CAST(:student_id AS uuid))
),
turn_totals AS (
    SELECT s.user_id,
        COUNT(*) FILTER (
            WHERE CAST(:start_at AS timestamptz) IS NULL
               OR t.created_at >= CAST(:start_at AS timestamptz)
        ) AS questions_in_range,
        COUNT(*) AS questions_lifetime
    FROM interview_turns t
    JOIN interview_sessions s ON s.id = t.session_id
    JOIN students st ON st.id = s.user_id
    WHERE NULLIF(BTRIM(t.answer_text), '') IS NOT NULL
    GROUP BY s.user_id
),
session_totals AS (
    SELECT s.user_id,
        COUNT(*) FILTER (
            WHERE s.status = 'completed'
              AND (CAST(:start_at AS timestamptz) IS NULL
                   OR COALESCE(s.completed_at, s.started_at) >= CAST(:start_at AS timestamptz))
        ) AS interviews_in_range,
        COUNT(*) FILTER (WHERE s.status = 'completed') AS interviews_lifetime,
        COALESCE(SUM(LEAST(
            GREATEST(EXTRACT(EPOCH FROM (s.completed_at - s.started_at)), 0),
            CAST(:max_session_seconds AS numeric)
        )) FILTER (
            WHERE s.status = 'completed' AND s.completed_at IS NOT NULL
              AND (CAST(:start_at AS timestamptz) IS NULL
                   OR s.completed_at >= CAST(:start_at AS timestamptz))
        ), 0) AS practice_seconds_in_range,
        COALESCE(SUM(LEAST(
            GREATEST(EXTRACT(EPOCH FROM (s.completed_at - s.started_at)), 0),
            CAST(:max_session_seconds AS numeric)
        )) FILTER (
            WHERE s.status = 'completed' AND s.completed_at IS NOT NULL
        ), 0) AS practice_seconds_lifetime
    FROM interview_sessions s
    JOIN students st ON st.id = s.user_id
    GROUP BY s.user_id
),
rolled_up AS (
    SELECT st.id, st.full_name, st.email, st.user_type,
        LOWER(st.full_name) AS sort_full_name,
        CAST(COALESCE(tt.questions_in_range, 0) AS bigint) AS questions_answered,
        CAST(COALESCE(se.interviews_in_range, 0) AS bigint) AS interviews_completed,
        CAST(COALESCE(se.practice_seconds_in_range, 0) AS bigint) AS practice_time_seconds,
        CAST(COALESCE(tt.questions_lifetime, 0) AS bigint) AS questions_lifetime,
        CAST(COALESCE(se.interviews_lifetime, 0) AS bigint) AS interviews_lifetime,
        CAST(COALESCE(se.practice_seconds_lifetime, 0) AS bigint) AS practice_seconds_lifetime
    FROM students st
    LEFT JOIN turn_totals tt ON tt.user_id = st.id
    LEFT JOIN session_totals se ON se.user_id = st.id
),
classified AS (
    SELECT r.*,
        CASE
            WHEN r.questions_lifetime = 0 AND r.interviews_lifetime = 0
             AND r.practice_seconds_lifetime = 0 THEN 'never_started'
            WHEN r.questions_answered > 0 OR r.interviews_completed > 0 THEN 'active'
            ELSE 'inactive'
        END AS activity_status
    FROM rolled_up r
),
filtered AS (
    SELECT c.* FROM classified c
    WHERE (:status = 'all' OR c.activity_status = :status)
      AND (CAST(:search_pattern AS text) IS NULL
           OR c.full_name ILIKE CAST(:search_pattern AS text)
           OR c.email ILIKE CAST(:search_pattern AS text))
)
"""

RANGES = ("7d", "30d", "school_year", "all_time")
# What a student typed, and whether it counts as an answer. Only spaces are
# trimmed, so tabs and newlines alone count, as they always have.
ANSWERS = {
    "null": (None, False),
    "empty": ("", False),
    "one space": (" ", False),
    "spaces": ("     ", False),
    "long spaces": (" " * 20_000, False),
    "tab": ("\t", True),
    "newline": ("\n", True),
    "spaces and a tab": ("  \t  ", True),
    "leading spaces": ("   answer", True),
    "trailing spaces": ("answer   ", True),
    "long": ("".join(uuid.UUID(int=n * 7919**9).hex for n in range(300)), True),
    "long, leading spaces": (
        "    " + "".join(uuid.UUID(int=n * 104729**7).hex for n in range(300)), True,
    ),
}


def add_turns(conn, user_id, answers, *, at, status="completed"):
    session_id = conn.execute(
        text("insert into interview_sessions "
             "(user_id, session_type, status, session_plan, started_at, completed_at) "
             "values (:u, 'behavioral', :status, cast(:p as jsonb), :s, :c) returning id"),
        {"u": user_id, "status": status, "p": PLAN, "s": at - timedelta(minutes=10),
         "c": at if status == "completed" else None},
    ).scalar_one()
    for index, answer in enumerate(answers):
        conn.execute(
            text("insert into interview_turns "
                 "(session_id, turn_index, question, answer_text, created_at) "
                 "values (:sid, :i, cast(:q as jsonb), :a, :ts)"),
            {"sid": session_id, "i": index, "q": QUESTION, "a": answer, "ts": at},
        )


@pytest.fixture
def varied(database):
    """Students whose answers differ in ways the count could get wrong."""
    with database.begin() as conn:
        for name, (answer, _) in ANSWERS.items():
            user_id = add_student(conn, f"Only {name}")
            # Unfinished, so that the answer alone decides the activity status.
            add_turns(conn, user_id, [answer], at=NOW - timedelta(days=2), status="in_progress")
        every = [answer for answer, _ in ANSWERS.values()]
        user_id = add_student(conn, "Every Answer", grade="12th Grade")
        add_turns(conn, user_id, every, at=NOW - timedelta(days=3))
        add_turns(conn, user_id, every[::2], at=NOW - timedelta(days=90), status="abandoned")

        for range_key in RANGES[:-1]:
            start = domain.range_start(range_key, NOW)
            user_id = add_student(conn, f"Edge of {range_key}", user_type="recent_graduate")
            for seconds, count in ((-1, 1), (0, 2), (1, 4)):
                add_turns(conn, user_id, ["answer"] * count, at=start + timedelta(seconds=seconds))

        add_student(conn, "Nothing Yet")
        add_student(conn, "Finished Only", interviews=2, seconds=900, days_ago=45)
    # An index-only scan needs the visibility map.
    with database.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("vacuum analyze"))
    return database


def reference(conn, sql, *, range_key, status="all", search=None, student_id=None):
    params = {
        "student_user_types": list(domain.STUDENT_USER_TYPES),
        "student_id": student_id,
        "start_at": domain.range_start(range_key, NOW),
        "max_session_seconds": domain.MAX_SESSION_SECONDS,
        "status": status,
        "search_pattern": f"%{domain.escape_like(search)}%" if search else None,
    }
    statement = text(REFERENCE_CTE + sql).bindparams(
        bindparam("student_user_types", expanding=True)
    )
    return conn.execute(statement, params).mappings().all()


def totals(row):
    return (row["questions_answered"], row["interviews_completed"], row["practice_time_seconds"])


def test_the_list_and_details_match_the_old_sql(varied):
    """Every range, status, sort and search, with the app made to use the new index."""
    with varied.connect() as old, varied.connect() as new:
        # As before migration 0013: the answers are read from the table.
        for setting in ("enable_indexscan", "enable_indexonlyscan", "enable_bitmapscan"):
            old.execute(text(f"set {setting} = off"))
        new.execute(text("set enable_seqscan = off"))
        # That makes the plans look costly enough to compile, hundreds of times.
        for connection in (old, new):
            connection.execute(text("set jit = off"))
        with Session(bind=new) as db:
            for range_key in RANGES:
                for status in ("all", "active", "inactive", "never_started"):
                    for sort_by in domain.SORT_COLUMNS:
                        for order in ("asc", "desc"):
                            for search in (None, "long", "edge_of", "%", "nobody"):
                                expected = reference(
                                    old,
                                    "SELECT * FROM filtered ORDER BY "
                                    + domain.order_by_clause(sort_by, order),
                                    range_key=range_key, status=status, search=search,
                                )
                                found = service.list_students(
                                    db, search=search, status=status, range_key=range_key,
                                    sort_by=sort_by, sort_order=order, page=1, page_size=100,
                                    now=NOW,
                                )
                                case = (range_key, status, sort_by, order, search)
                                assert found.total_count == len(expected), case
                                assert [
                                    (s.id, s.full_name, s.questions_answered,
                                     s.interviews_completed, s.practice_time_seconds)
                                    for s in found.students
                                ] == [
                                    (str(row["id"]), row["full_name"], *totals(row))
                                    for row in expected
                                ], case

                for row in reference(old, "SELECT * FROM filtered", range_key=range_key):
                    details = service.get_student_details(
                        db, str(row["id"]), range_key=range_key, now=NOW
                    )
                    assert (details.full_name, details.email, details.questions_answered,
                            details.interviews_completed, details.practice_time_seconds) == (
                        row["full_name"], row["email"], *totals(row)
                    ), (range_key, row["full_name"])


def test_only_non_blank_answers_are_counted(varied):
    """The rule itself, so that the two queries cannot agree on a wrong one."""
    with Session(bind=varied) as db:
        counted = {s.full_name: s.questions_answered for s in query(db, page_size=100).students}

    for name, (_, answered) in ANSWERS.items():
        assert counted[f"Only {name}"] == int(answered), name


@pytest.mark.parametrize("call", ["list", "details"])
def test_the_answers_are_counted_from_the_index_alone(varied, call):
    # Fails if the query's condition and the index's stop being the same: the
    # partial index could then not be used at all.
    sent = []

    def record(_connection, _cursor, statement, parameters, *_rest):
        sent.append((statement, parameters))

    with varied.connect() as conn:
        student = str(conn.execute(
            text("select id from app_users where name = 'Every Answer'")
        ).scalar_one())
        conn.execute(text("set enable_seqscan = off"))
        with Session(bind=conn) as db:
            event.listen(conn, "before_cursor_execute", record)
            if call == "list":
                query(db)
            else:
                service.get_student_details(db, student, range_key="30d")
            event.remove(conn, "before_cursor_execute", record)

        [(statement, parameters)] = sent
        plan = "\n".join(conn.exec_driver_sql(f"EXPLAIN {statement}", parameters).scalars())

    assert "Index Only Scan using interview_turns_answered_idx" in plan, plan
