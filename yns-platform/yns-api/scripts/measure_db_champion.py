"""What makes the champion student list faster (engineering plan, 15b step 2).

Run with ``python -m scripts.measure_db_indexes --only champion``. Each option is the
query's test for an answered question and at most one index on the answers.
"""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from statistics import median, quantiles
from typing import Any, Callable, Iterator

from sqlalchemy import text

from scripts import measure_db_indexes as indexes
from scripts import measure_db_seed as seed

TODAY = "NULLIF(BTRIM(t.answer_text), '') IS NOT NULL"
# The same rule, but the whole answer is trimmed only if it starts with a space.
FIRST_CHARACTER = (
    "CASE LEFT(t.answer_text, 1) WHEN ' ' THEN BTRIM(t.answer_text) <> '' "
    "ELSE t.answer_text <> '' END"
)
INDEX_NAME = "interview_turns_answered_idx"
FULL_INDEX = f"CREATE INDEX {INDEX_NAME} ON interview_turns (session_id, created_at)"
PARTIAL_INDEX = f"{FULL_INDEX} WHERE NULLIF(BTRIM(answer_text), '') IS NOT NULL"
OPTIONS = {
    "nothing": (TODAY, None),
    "query: first character": (FIRST_CHARACTER, None),
    "partial index": (TODAY, PARTIAL_INDEX),
    "full index": (TODAY, FULL_INDEX),
}
# New answers, each then scored, that no vacuum has seen.
UNVACUUMED_ANSWERS = 15_000
AT_ONCE = 20
REQUESTS_AT_ONCE = 200

_NEW_ANSWERS = (
    "INSERT INTO interview_turns (session_id, turn_index, question, answer_text, created_at) "
    "SELECT session_id, turn_index + 100, question, answer_text, now() "
    "FROM interview_turns ORDER BY created_at DESC LIMIT {count}"
)
_SAVE_SCORES = (
    "UPDATE interview_turns t SET evaluation = o.evaluation, evaluation_status = 'scored', "
    "evaluation_source = o.evaluation_source, scoring_claimed_at = NULL "
    "FROM interview_turns o WHERE t.turn_index >= 100 "
    "AND o.session_id = t.session_id AND o.turn_index = t.turn_index - 100"
)


def writes() -> dict[str, tuple[str, str]]:
    # The seeded pages are full, where no update can be HOT. In use a new answer's page has room.
    room = "ALTER TABLE interview_turns SET (fillfactor = 50); "
    shared = indexes.writes()
    new_answers = room + shared["insert answers"][1]
    return {
        "insert answers": shared["insert answers"],
        "edit answers": (new_answers, shared["edit answers"][1]),
        "save a score": (new_answers, _SAVE_SCORES),
    }


@contextmanager
def condition(answered: str) -> Iterator[None]:
    """Run the app's champion queries with this test for an answered question."""
    from app.api.champion import service

    original = service._BASE_CTE
    if TODAY not in original:
        raise SystemExit("The champion query no longer has the condition this script compares.")
    service._BASE_CTE = original.replace(TODAY, answered)
    try:
        yield
    finally:
        service._BASE_CTE = original


def readers(people: seed.People) -> dict[str, Callable[[], Any]]:
    from app.api.champion import domain
    from app.api.champion import service
    from app.database import SessionLocal

    def listed(range_key: str) -> None:
        with SessionLocal() as db:
            service.list_students(
                db, search=None, status=domain.DEFAULT_STATUS, range_key=range_key,
                sort_by=domain.DEFAULT_SORT_BY, sort_order=domain.DEFAULT_SORT_ORDER,
                page=1, page_size=domain.DEFAULT_PAGE_SIZE,
            )

    def details(student: str) -> None:
        with SessionLocal() as db:
            assert service.get_student_details(db, student, range_key=domain.DEFAULT_RANGE)

    return {
        "list, 30 days (default)": lambda: listed("30d"),
        "list, all time": lambda: listed("all_time"),
        "list, 7 days": lambda: listed("7d"),
        "details, typical student": lambda: details(people.typical[0]),
        "details, heavy student": lambda: details(people.heavy),
    }


def at_once(call: Callable[[], Any], requests: int) -> dict[str, float]:
    """Latency in ms with ``AT_ONCE`` threads asking, after a warm-up."""

    def timed(_number: int) -> float:
        start = time.perf_counter()
        call()
        return (time.perf_counter() - start) * 1000

    with ThreadPoolExecutor(AT_ONCE) as pool:
        list(pool.map(timed, range(AT_ONCE)))
        taken = list(pool.map(timed, range(requests)))
    return {"p50": median(taken), "p95": quantiles(taken, n=20, method="inclusive")[-1]}


def heap_fetches(plans: str) -> int:
    return sum(int(count) for count in re.findall(r"Heap Fetches: (\d+)", plans))


def build_seconds(admin: Any, statement: str) -> float:
    with admin.begin() as connection:
        connection.execute(text(f"DROP INDEX {INDEX_NAME}"))
    start = time.perf_counter()
    with admin.begin() as connection:
        connection.execute(text(statement))
    taken = time.perf_counter() - start
    indexes.vacuum(admin, "VACUUM (ANALYZE)")
    return taken


def measure(engine: Any, admin: Any, people: seed.People, runs: int, smoke: bool) -> dict:
    # Autovacuum would refresh the visibility map at a time of its own choosing.
    with admin.begin() as connection:
        connection.execute(text(
            "ALTER TABLE interview_turns SET "
            "(autovacuum_enabled = false, toast.autovacuum_enabled = false)"
        ))
    measured = {}
    for name, (answered, index) in OPTIONS.items():
        print(f"measuring champion list: {name}", flush=True)
        indexes.set_indexes(admin, None, None, index)
        result: dict[str, Any] = {"build": build_seconds(admin, index) if index else 0.0}
        result["bytes"] = indexes.index_bytes(admin, INDEX_NAME)
        with condition(answered):
            calls = readers(people)
            result["reads"] = indexes.measure_reads(engine, calls, runs)
            result["at_once"] = at_once(
                calls["list, 30 days (default)"], 2 * AT_ONCE if smoke else REQUESTS_AT_ONCE
            )
            result["writes"] = indexes.measure_writes(admin, runs, writes(), count_hot=True)
            with admin.begin() as connection:
                count = 100 if smoke else UNVACUUMED_ANSWERS
                connection.execute(text(_NEW_ANSWERS.format(count=count)))
                connection.execute(text(_SAVE_SCORES))
            result["unvacuumed"] = indexes.measure_reads(engine, calls, runs)
            with admin.begin() as connection:
                connection.execute(text("DELETE FROM interview_turns WHERE turn_index >= 100"))
        measured[name] = result
    return measured


def markdown(measured: dict[str, dict]) -> str:
    def table(header: str, rows: list[tuple[str, Callable[[dict], str]]]) -> str:
        lines = [[header, *measured], ["---"] * (len(measured) + 1)]
        lines += [[name, *(cell(option) for option in measured.values())] for name, cell in rows]
        return "\n".join("| " + " | ".join(line) + " |" for line in lines)

    first = next(iter(measured.values()))
    return "\n\n".join([
        indexes.markdown("The champion student list", measured, "new index"),
        table("Index build", [("seconds", lambda o: f"{o['build']:.2f}")]),
        table(f"List, {AT_ONCE} at once", [
            ("p50 / p95", lambda o: f"{o['at_once']['p50']:.0f} / {o['at_once']['p95']:.0f} ms"),
        ]),
        table(f"After {UNVACUUMED_ANSWERS:,} new scored answers, no vacuum", [
            (name, lambda o, name=name: (
                f"{o['unvacuumed'][name]['server_ms']:.2f} ms, "
                f"{o['unvacuumed'][name]['buffers_hit'] + o['unvacuumed'][name]['buffers_read']:,} "
                f"buffers, {heap_fetches(o['unvacuumed'][name]['plans']):,} heap fetches"
            ))
            for name in first["unvacuumed"]
        ]),
    ])


def plans_text(measured: dict[str, dict]) -> str:
    unvacuumed = {name: {"reads": option["unvacuumed"]} for name, option in measured.items()}
    return indexes.plans_text("champion", measured) + indexes.plans_text(
        "champion, unvacuumed", unvacuumed
    )
