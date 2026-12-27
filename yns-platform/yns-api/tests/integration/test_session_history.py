"""The history list against a real PostgreSQL: pages, search, type filter, ownership."""

import base64
import json
import random
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text

from app import tracing
from app.database import SessionLocal
from app.dependencies import get_current_student
from app.main import app
from app.models import AppUser, InterviewFollowUp, InterviewSession, InterviewTurn
from scripts.measure_db_probe import explain

pytestmark = pytest.mark.database

START = datetime(2026, 3, 1, 12, 0, 0, 123456, tzinfo=timezone.utc)


def add_student(email):
    user_id = str(uuid.uuid4())
    with SessionLocal.begin() as db:
        db.add(AppUser(
            id=user_id, email=email, user_type="college_student",
            created_at=START, updated_at=START,
        ))
    return user_id


@pytest.fixture
def student(database, monkeypatch):
    monkeypatch.setitem(SessionLocal.kw, "bind", database)
    user_id = add_student("maya@example.org")
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: user_id)
    return user_id


@pytest.fixture
def client(student):
    return TestClient(app)


def question(text_="Question?", intent="Purpose", rubric_focus=("specificity",)):
    return {"text": text_, "intent": intent, "rubric_focus": list(rubric_focus)}


def turn(answer="An answer", asked="Question?", follow_ups=(), evaluation=None):
    return {"answer": answer, "asked": asked, "follow_ups": follow_ups, "evaluation": evaluation}


def add_session(
    user_id, *, created_at=START, turns=(), plan=None, session_type="behavioral",
    status="completed",
):
    session_id = str(uuid.uuid4())
    plan = {"session_type": session_type, "questions": [question()]} if plan is None else plan
    with SessionLocal.begin() as db:
        db.add(InterviewSession(
            id=session_id, user_id=user_id, session_type=session_type, status=status,
            session_plan=plan, started_at=created_at, created_at=created_at,
            completed_at=created_at + timedelta(minutes=5),
        ))
        db.flush()
        for index, item in enumerate(turns):
            turn_id = str(uuid.uuid4())
            asked = item["asked"]
            db.add(InterviewTurn(
                id=turn_id, session_id=session_id, turn_index=index,
                question={"text": asked} if isinstance(asked, str) else asked,
                answer_text=item["answer"], evaluation=item["evaluation"], created_at=created_at,
            ))
            db.flush()
            for sequence, (asked_again, reply) in enumerate(item["follow_ups"], 1):
                db.add(InterviewFollowUp(
                    turn_id=turn_id, sequence=sequence, kind="probe", question=asked_again,
                    reply_text=reply, created_at=created_at,
                ))
    return session_id


def get(client, **params):
    response = client.get("/api/sessions/", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def every_page(client, **params):
    ids, cursor = [], None
    while True:
        page = get(client, **params, **({"cursor": cursor} if cursor else {}))
        ids += [session["session_id"] for session in page["sessions"]]
        cursor = page["next_cursor"]
        if cursor is None:
            return ids
        assert len(page["sessions"]) == params.get("limit", 20)


def newest_first(created):
    """Session ids in the list's order, from ``{id: created_at}``."""
    return sorted(created, key=lambda id_: (created[id_], uuid.UUID(id_).bytes), reverse=True)


# Pages


@pytest.mark.parametrize("limit", [1, 3, 20, 50])
def test_pages_joined_together_are_the_whole_list(client, student, limit):
    # Several share a time, and others differ by a microsecond.
    created = {}
    for number in range(23):
        moment = START + timedelta(microseconds=number // 4)
        created[add_session(student, created_at=moment)] = moment
    add_session(student, status="in_progress")
    add_session(student, status="abandoned")

    assert every_page(client, limit=limit) == newest_first(created)


def test_the_default_page_is_20_and_a_full_last_page_has_no_cursor(client, student):
    for number in range(40):
        add_session(student, created_at=START + timedelta(minutes=number))

    first = get(client)
    second = get(client, cursor=first["next_cursor"])

    assert len(first["sessions"]) == len(second["sessions"]) == 20
    assert first["next_cursor"] and second["next_cursor"] is None


def test_an_interview_added_between_pages_shifts_nothing(client, student):
    created = {}
    for number in range(6):
        moment = START + timedelta(minutes=number)
        created[add_session(student, created_at=moment)] = moment
    first = get(client, limit=3)

    add_session(student, created_at=START + timedelta(hours=1))
    rest = get(client, limit=3, cursor=first["next_cursor"])

    seen = [session["session_id"] for session in first["sessions"] + rest["sessions"]]
    assert seen == newest_first(created)
    assert rest["next_cursor"] is None


def cursor_of(position):
    return base64.urlsafe_b64encode(position.encode()).decode()


@pytest.mark.parametrize("cursor", [
    "nonsense", "é", "a b", "====",
    cursor_of("2026-01-01T00:00:00+00:00"),
    cursor_of("2026-01-01T00:00:00+00:00 not-an-id"),
    cursor_of(f"2026-01-01T00:00:00 {uuid.UUID(int=1)}"),
    cursor_of(f"not-a-time {uuid.UUID(int=1)}"),
    cursor_of(f"0001-01-01T00:00:00+14:00 {uuid.UUID(int=1)}"),
    base64.urlsafe_b64encode(b"\xff\xfe").decode(),
    "x" * 201,
])
def test_a_malformed_cursor_is_refused(client, cursor):
    assert client.get("/api/sessions/", params={"cursor": cursor}).status_code in (400, 422)


def test_a_cursor_with_a_wide_offset_is_read_as_the_same_moment(client, student):
    add_session(student)

    later = cursor_of(f"2026-03-02T11:00:00+23:00 {uuid.UUID(int=1)}")
    assert get(client, cursor=later)["sessions"] == []


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 51}, {"type": "other"}])
def test_bad_parameters_are_refused(client, params):
    assert client.get("/api/sessions/", params=params).status_code == 422


def test_another_students_interviews_and_cursor_reveal_nothing(client, student, monkeypatch):
    other = add_student("other@example.org")
    theirs = [
        add_session(other, created_at=START + timedelta(minutes=number), turns=[turn("secret")])
        for number in range(3)
    ]
    mine = add_session(student, created_at=START - timedelta(days=1))
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: other)
    their_cursor = get(client, limit=1)["next_cursor"]
    monkeypatch.setitem(app.dependency_overrides, get_current_student, lambda: student)

    for params in ({}, {"cursor": their_cursor}):
        assert [s["session_id"] for s in get(client, **params)["sessions"]] == [mine]
    assert get(client, q="secret")["sessions"] == []
    assert theirs


# Type filter


def test_the_type_filter_matches_what_the_summary_shows(client, student):
    created = {}
    for number, (column, planned) in enumerate([
        ("behavioral", "resume"), ("behavioral", "job_posting"), ("behavioral", None),
        ("technical", ""), ("mixed", "mixed"), ("technical", "behavioral"),
    ]):
        plan = {"questions": []} | ({} if planned is None else {"session_type": planned})
        moment = START + timedelta(minutes=number)
        created[add_session(student, created_at=moment, plan=plan, session_type=column)] = moment
    shown = {s["session_id"]: s["session_type"] for s in get(client, limit=50)["sessions"]}

    for wanted in ("behavioral", "technical", "resume", "job_posting", "mixed"):
        expected = [id_ for id_ in newest_first(created) if shown[id_] == wanted]
        assert expected
        assert every_page(client, type=wanted, limit=1) == expected


# Search


def old_rule(column, plan, turns, query):
    """``_session_matches_query`` as it was, but matching each field on its own."""
    normalized_query = query.strip().lower()
    if not normalized_query:
        return True

    searchable_values = [
        column or "",
        plan.get("session_type") or "",
        (plan.get("session_type") or "").replace("_", " "),
    ]
    for planned in plan.get("questions") or []:
        searchable_values.extend([
            planned.get("text") or "",
            planned.get("intent") or "",
            " ".join(planned.get("rubric_focus") or []),
        ])
    for item in turns:
        asked = item["asked"]
        answer_text = str(item["answer"] or "")
        searchable_values.extend([
            ({"text": asked} if isinstance(asked, str) else asked or {}).get("text") or "",
            answer_text,
        ])
        if answer_text.strip():
            # The list shows one follow-up: the latest.
            follow_up = item["follow_ups"][-1] if item["follow_ups"] else ("", "")
            searchable_values.extend([follow_up[0] or "", follow_up[1] or ""])
            evaluation = item["evaluation"] or {}
            searchable_values.extend(evaluation.get("notable_strengths") or [])
            searchable_values.extend(evaluation.get("notable_gaps") or [])

    return any(normalized_query in value.lower() for value in searchable_values)


WORDS = [
    "Robotics", "ÉCOLE", "straße", "Ωmega", "Привет", "100%", "a_b", "c\\d", "50% off",
    "x_%\\y", "O'Brien", ":name", "{brace}", "two words", "tab\there", "line\nbreak", "🤖 bot",
]


def varied_sessions(rng):
    """``(column type, plan, turns)`` with each word in only a few places."""
    def word():
        return f"{rng.choice(WORDS)} {rng.randrange(40)}"

    def maybe(value, share=0.6):
        return value if rng.random() < share else None

    for number in range(60):
        column = rng.choice(["behavioral", "technical", "mixed"])
        planned = rng.choice([column, "resume", "job_posting", None, ""])
        plan = {"questions": [
            question(word(), word(), [word(), word()]) for _ in range(rng.randrange(3))
        ]}
        if planned is not None:
            plan["session_type"] = planned
        turns = [
            turn(
                rng.choice([word(), word(), "", " \n\t", "\u00a0\u2003", None]),
                word(),
                [(word(), maybe(word())) for _ in range(rng.choice([0, 0, 1, 2]))],
                maybe({"notable_strengths": [word()], "notable_gaps": [word(), word()]}),
            )
            for _ in range(rng.randrange(4))
        ]
        yield column, plan, turns


def test_search_finds_what_the_old_python_rule_found(client, student):
    rng = random.Random(15)
    sessions, created = {}, {}
    for number, (column, plan, turns) in enumerate(varied_sessions(rng)):
        moment = START + timedelta(minutes=number)
        id_ = add_session(
            student, created_at=moment, plan=plan, turns=turns, session_type=column
        )
        sessions[id_], created[id_] = (column, plan, turns), moment

    values = sorted({
        value
        for _, plan, turns in sessions.values()
        for value in [
            *(v for q in plan["questions"] for v in (q["text"], q["intent"], *q["rubric_focus"])),
            *(t["answer"] for t in turns if t["answer"]),
            *(v for t in turns for pair in t["follow_ups"] for v in pair if v),
            *(v for t in turns if t["evaluation"] for k in t["evaluation"].values() for v in k),
        ]
    })
    queries = [
        "%", "_", "\\", "%%", "_%", "x_%\\y", "a%b", "école", "ÉcOlE", "STRASSE", "STRAẞE",
        "ωMEGA", "приВет", "job_posting", "job posting", "JOB POST", "behavioral", "  robotics  ",
        "   ", "", "no such thing", ":name", ":query", "'", "🤖", "\u00a0", "specificity",
        *WORDS, *(value.upper() for value in rng.sample(values, 60)), *rng.sample(values, 60),
    ]
    order = newest_first(created)
    matched = 0
    for query in queries:
        expected = [id_ for id_ in order if old_rule(*sessions[id_], query)]
        matched += 0 < len(expected) < len(order)
        assert every_page(client, q=query, limit=50) == expected, repr(query)
    assert matched > 100  # The queries really tell the interviews apart.
    robotics = [id_ for id_ in order if old_rule(*sessions[id_], "robotics")]
    assert len(robotics) > 2 and every_page(client, q="robotics", limit=2) == robotics


@pytest.mark.parametrize("answer, found", [("I did.", True), (" \u00a0\n", False), ("", False)])
def test_follow_ups_and_evaluations_count_only_for_an_answer(client, student, answer, found):
    add_session(student, turns=[turn(
        answer, follow_ups=[("Which bakeries?", "Twelve shops.")],
        evaluation={"notable_strengths": ["Vivid"], "notable_gaps": ["Outcome"]},
    )])

    for query in ("bakeries", "twelve", "vivid", "outcome"):
        assert bool(get(client, q=query)["sessions"]) is found, query


def test_a_search_does_not_run_across_two_fields(client, student):
    add_session(student, turns=[turn("left", asked="right")])

    assert get(client, q="right left")["sessions"] == []


def test_a_search_runs_across_the_entries_of_one_rubric_focus(client, student):
    plan = {"questions": [question(rubric_focus=["specificity", "alignment"])]}
    add_session(student, plan=plan)

    assert old_rule("behavioral", plan, [], "specificity alignment")
    assert len(get(client, q="specificity alignment")["sessions"]) == 1


@pytest.mark.parametrize("questions, asked, evaluation", [
    ("text", 7, "text"),
    (None, None, 5),
    ({"text": "Lone"}, [], ["a"]),
    ([None, 3, "q", {"text": 5, "rubric_focus": "one"}], {"text": {}}, {"notable_gaps": "gap"}),
    ([{"rubric_focus": [None, 2, {}]}], {}, {"notable_strengths": None, "notable_gaps": {}}),
])
def test_odd_old_json_does_not_break_search(client, student, questions, asked, evaluation):
    add_session(
        student, plan={"session_type": "behavioral", "questions": questions or []},
        turns=[turn("answer", asked=asked if asked is not None else {}, evaluation=evaluation)],
    )

    for query in ("answer", "nothing like it"):
        get(client, q=query)


@pytest.mark.parametrize("params", [{}, {"q": "behavioral"}])
def test_an_interview_without_questions_is_listed(client, student, params):
    empty = add_session(student, plan={})

    (listed,) = get(client, **params)["sessions"]

    assert (listed["session_id"], listed["question_count"]) == (empty, 0)


@pytest.mark.parametrize("plan", ["null", "5", "[]", '"words"', "{}", '{"questions": "x"}'])
def test_a_plan_of_the_wrong_shape_does_not_break_a_search_that_misses(
    client, student, database, plan
):
    add_session(student)
    with database.begin() as connection:
        connection.execute(
            text("update interview_sessions set session_plan = cast(:plan as jsonb)"),
            {"plan": plan},
        )

    assert get(client, q="nothing like it")["sessions"] == []


def test_a_nul_in_the_search_finds_nothing(client, student):
    add_session(student, turns=[turn("answer")])

    assert get(client, q="ans\x00wer") == {"sessions": [], "next_cursor": None}


def test_the_search_term_is_not_traced(client, student, database, monkeypatch, tmp_path):
    add_session(student, turns=[turn("MARKER-SEARCH-c04e")])
    path = tmp_path / "spans.jsonl"
    monkeypatch.setenv("TRACING", "file")
    monkeypatch.setenv("TRACE_FILE", str(path))
    tracing.setup(app, "yns-api", database)
    try:
        assert len(get(client, q="MARKER-SEARCH-c04e")["sessions"]) == 1
        tracing.flush()
        written = path.read_text()
    finally:
        tracing.shutdown()

    assert written and "MARKER-SEARCH" not in written


# Cost


def rows_read_for_a_page(client, database, **params):
    statements = []

    def record(_connection, _cursor, statement, parameters, *_rest):
        statements.append((statement, parameters))

    event.listen(database, "before_cursor_execute", record)
    try:
        page = get(client, **params)
    finally:
        event.remove(database, "before_cursor_execute", record)
    connection = database.raw_connection()
    try:
        # The page, its answers and their follow-ups, however long the history is.
        assert len(statements) == 3
        return page, explain(connection, statements)["rows_read"]
    finally:
        connection.close()


@pytest.mark.parametrize("params", [{}, {"q": "everywhere"}])
def test_a_page_reads_no_more_rows_as_the_history_grows(client, student, database, params):
    def grow(start, count):
        sessions, turns = [], []
        for number in range(start, start + count):
            session_id, moment = str(uuid.uuid4()), START - timedelta(minutes=number)
            sessions.append({"id": session_id, "user": student, "at": moment})
            turns += [{"session": session_id, "index": i, "at": moment} for i in range(3)]
        with database.begin() as connection:
            connection.execute(text(
                "insert into interview_sessions (id, user_id, session_type, status,"
                " session_plan, started_at, created_at) values (:id, :user, 'behavioral',"
                " 'completed', cast(:plan as jsonb), :at, :at)"
            ), [row | {"plan": json.dumps({"questions": []})} for row in sessions])
            connection.execute(text(
                "insert into interview_turns (session_id, turn_index, question, answer_text,"
                " created_at) values (:session, :index, '{}', 'everywhere', :at)"
            ), turns)
            connection.execute(text("analyze"))

    grow(0, 500)
    first, small = rows_read_for_a_page(client, database, **params)
    cursor = first["next_cursor"]
    grow(500, 2500)

    page, large = rows_read_for_a_page(client, database, **params)
    later, deep = rows_read_for_a_page(client, database, cursor=cursor, **params)

    assert len(page["sessions"]) == len(later["sessions"]) == 20
    # 21 interviews, their answers, and the 20 summaries' own answers.
    assert max(small, large, deep) <= 21 * 4 + 20 * 3
