"""Which indexes the history list and the answer readers need (engineering plan, 15b).

From yns-api/, with the test database running:

    .venv/bin/python -m scripts.measure_db_indexes --smoke  # under 1 minute
    .venv/bin/python -m scripts.measure_db_indexes          # a few minutes
    .venv/bin/python -m scripts.measure_db_indexes --only champion  # the mentor's list

Seeds a throwaway database, then tries each index option: its size, the plan and
server time of every reader, and the time and WAL of inserting and updating
sessions and answers. Results go to yns-platform/docs/benchmarks/<label>.md and
-plans.txt. Any database but the local test one is refused.
"""

import argparse
import uuid
from datetime import datetime, timezone
from statistics import median
from typing import Any, Callable

from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import NullPool

from scripts import measure_db_paths as paths
from scripts import measure_db_seed as seed
from scripts.load_test_scoring import use_database
from scripts.measure_db_probe import explain
from tests.integration import local_db

# Nothing from ``app`` is imported up here: see measure_db_paths.main().

LIST_INDEXES = {
    "no list index": None,
    "partial (user_id, created_at DESC, id DESC) completed": (
        "CREATE INDEX measured_list_idx ON interview_sessions "
        "(user_id, created_at DESC, id DESC) WHERE status = 'completed'"
    ),
    "full (user_id, status, created_at, id)": (
        "CREATE INDEX measured_list_idx ON interview_sessions (user_id, status, created_at, id)"
    ),
}
TURN_INDEX = "CREATE INDEX interview_turns_session_id_idx ON interview_turns (session_id)"
TURN_INDEXES = {"with session_id index": TURN_INDEX, "without it": None}
ROWS_WRITTEN = 5000
# The seed scores every answer. In use a few are waiting, and so is the report of an
# interview with one, which is what makes the sweep look at answers.
PENDING_SHARE = 0.01
WAITING_REPORTS = 200


def add_pending_work(connection: Any) -> None:
    """Mark a share of the seeded answers as waiting. Changes only this copy of the data."""
    connection.execute(text("SELECT setseed(0.15)"))
    connection.execute(
        text(
            "UPDATE interview_turns SET evaluation_status = 'pending', evaluation = NULL, "
            "evaluation_source = NULL WHERE random() < :share"
        ),
        {"share": PENDING_SHARE},
    )
    connection.execute(
        text(
            "INSERT INTO report_jobs (session_id, status, updated_at) "
            "SELECT session_id, 'pending', now() - interval '1 hour' FROM interview_turns "
            "WHERE evaluation_status = 'pending' GROUP BY session_id ORDER BY session_id "
            "LIMIT :jobs"
        ),
        {"jobs": WAITING_REPORTS},
    )


def writes() -> dict[str, tuple[str, str]]:
    """``name: (setup, the statement timed)``. Each runs in a transaction that is rolled back."""
    new_sessions = (
        "INSERT INTO interview_sessions "
        "(id, user_id, session_type, status, session_plan, started_at, created_at) "
        "SELECT gen_random_uuid(), user_id, session_type, 'in_progress', session_plan, now(), now() "
        f"FROM interview_sessions LIMIT {ROWS_WRITTEN}"
    )
    new_turns = (
        "INSERT INTO interview_turns "
        "(session_id, turn_index, question, answer_text, created_at) "
        "SELECT session_id, turn_index + 100, question, answer_text, now() "
        f"FROM interview_turns LIMIT {ROWS_WRITTEN}"
    )
    return {
        "insert sessions": ("", new_sessions),
        "complete sessions": (
            new_sessions,
            "UPDATE interview_sessions SET status = 'completed', completed_at = now() "
            "WHERE status = 'in_progress'",
        ),
        "insert answers": ("", new_turns),
        "edit answers": (
            new_turns,
            "UPDATE interview_turns SET answer_text = answer_text || ' more', "
            "answer_version = answer_version + 1 WHERE turn_index >= 100",
        ),
    }


def readers(people: seed.People) -> dict[str, Callable[[], Any]]:
    """The app's own functions that read either table."""
    from app.api.champion import domain
    from app.api.champion import service as champion
    from app.api.reports import sweep
    from app.api.sessions import history
    from app.database import SessionLocal
    from app.services import session_store

    heavy = people.heavy
    listed = session_store.get_sessions_for_user(heavy)
    deep = history.get_history_page(heavy, limit=50)
    for _ in range(len(listed) // 100):
        deep = history.get_history_page(heavy, limit=50, cursor=deep.next_cursor)
    one = listed[0]["id"]

    def page(**options: Any) -> None:
        found = history.get_history_page(heavy, limit=20, **options)
        session_store.get_turns_for_sessions([session["id"] for session in found.sessions])

    def champion_list() -> None:
        with SessionLocal() as db:
            champion.list_students(
                db, search=None, status=domain.DEFAULT_STATUS, range_key=domain.DEFAULT_RANGE,
                sort_by=domain.DEFAULT_SORT_BY, sort_order=domain.DEFAULT_SORT_ORDER,
                page=1, page_size=domain.DEFAULT_PAGE_SIZE,
            )

    return {
        "list, first page": page,
        "list, deep page": lambda: page(cursor=deep.next_cursor),
        "list, type filter": lambda: page(session_type="technical"),
        "search, common word": lambda: page(query=seed.SEARCH_WORD),
        "search, no match": lambda: page(query="no such words anywhere"),
        "one session's answers": lambda: session_store.get_turns_for_session(one),
        "one answer": lambda: session_store.get_turn(one, 3),
        "dashboard stats": lambda: session_store.get_dashboard_stats_for_user(heavy),
        "all completed sessions": lambda: session_store.get_sessions_for_user(heavy),
        "unfinished session": lambda: session_store.get_unfinished_session(heavy),
        "daily limit": lambda: session_store.reached_daily_limit(heavy),
        "champion list": champion_list,
        "weekly progress": lambda: session_store.get_weekly_progress_for_user(heavy),
        # Every waiting job has a waiting answer, so this takes none and changes nothing.
        "sweep, reports awaiting answers": lambda: sweep._sweep_reports(sweep.MAX_REPORTS),
    }


def capture(engine: Any, call: Callable[[], Any]) -> list[tuple[str, Any]]:
    statements: list[tuple[str, Any]] = []

    def record(_connection, _cursor, statement, parameters, *_rest):
        statements.append((statement, parameters))

    event.listen(engine, "before_cursor_execute", record)
    try:
        call()
    finally:
        event.remove(engine, "before_cursor_execute", record)
    return statements


def measure_reads(engine: Any, calls: dict[str, Callable[[], Any]], runs: int) -> dict[str, Any]:
    results = {}
    for name, call in calls.items():
        statements = capture(engine, call)
        connection = engine.raw_connection()
        try:
            explain(connection, statements)  # Warms the cache.
            plans = [explain(connection, statements) for _ in range(runs)]
        finally:
            connection.close()
        results[name] = plans[-1] | {"server_ms": median(plan["server_ms"] for plan in plans)}
    return results


def measure_writes(
    admin: Any, runs: int, statements: dict[str, tuple[str, str]] | None = None,
    *, count_hot: bool = False,
) -> dict[str, dict[str, float]]:
    """Time and WAL of each write.

    The first change to a page after a checkpoint logs the whole page, so WAL depends on when
    the last checkpoint was. Each write starts with one, then an uncounted run that logs those
    pages. The number of whole pages left is reported, to show that it worked.
    """
    results = {}
    for name, (setup, statement) in (statements or writes()).items():
        taken = []
        updated = (0, 0)
        checkpoint(admin)
        for _ in range(runs + 1):
            with admin.connect() as connection:
                if setup:
                    connection.execute(text(setup))
                report = connection.execute(
                    text(f"EXPLAIN (ANALYZE, WAL, FORMAT JSON) {statement}")
                ).scalar_one()[0]
                if count_hot:
                    updated = connection.execute(text(
                        "SELECT n_tup_upd, n_tup_hot_upd FROM pg_stat_xact_user_tables "
                        "WHERE relname = 'interview_turns'"
                    )).one()
                connection.rollback()
            plan = report["Plan"]
            taken.append((
                report["Execution Time"], plan["WAL Bytes"], plan["WAL Records"], plan["WAL FPI"],
            ))
            vacuum(admin, "VACUUM")
        ms, wal, records, pages = (median(values) for values in zip(*taken[1:]))
        results[name] = {
            "ms": ms, "wal_mb": wal / 2**20, "wal_records": records, "wal_pages": pages,
        }
        if updated[0]:
            results[name]["hot_share"] = updated[1] / updated[0]
    return results


def checkpoint(admin: Any) -> None:
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("CHECKPOINT"))


def vacuum(admin: Any, command: str) -> None:
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        for table in ("interview_sessions", "interview_turns"):
            connection.execute(text(f"{command} {table}"))


def set_indexes(
    admin: Any, list_index: str | None, turn_index: str | None, answered_index: str | None = None
) -> None:
    """Make just these, on tables and other indexes rebuilt so no option inherits bloat."""
    with admin.begin() as connection:
        for name in ("measured_list_idx", "interview_sessions_history_idx",
                     "interview_turns_session_id_idx", "interview_turns_answered_idx"):
            connection.execute(text(f"DROP INDEX IF EXISTS {name}"))
        for statement in (list_index, turn_index, answered_index):
            if statement:
                connection.execute(text(statement))
    vacuum(admin, "VACUUM (FULL, ANALYZE)")
    vacuum(admin, "VACUUM (ANALYZE)")  # FULL leaves no visibility map.


def index_bytes(admin: Any, name: str) -> int:
    with admin.connect() as connection:
        return connection.scalar(
            text("SELECT coalesce(pg_relation_size(to_regclass(:name)), 0)"), {"name": name}
        )


def markdown(title: str, options: dict[str, dict], index_name: str) -> str:
    names = list(options)

    def table(header: str, rows: list[list[str]]) -> str:
        lines = [[header, *names], ["---"] * (len(names) + 1), *rows]
        return "\n".join("| " + " | ".join(line) + " |" for line in lines)

    first = options[names[0]]
    reads = [
        [name, *(
            f"{o['reads'][name]['server_ms']:.2f} ms, {o['reads'][name]['rows_read']:,} rows, "
            f"{o['reads'][name]['buffers_hit'] + o['reads'][name]['buffers_read']:,} buffers"
            for o in options.values()
        )]
        for name in first["reads"]
    ]
    written = [
        [f"{name} ({ROWS_WRITTEN:,} rows)", *(
            f"{o['writes'][name]['ms']:.0f} ms, {o['writes'][name]['wal_mb']:.2f} MB WAL, "
            f"{o['writes'][name]['wal_records']:,.0f} records, "
            f"{o['writes'][name]['wal_pages']:,.0f} whole pages"
            + (f", {o['writes'][name]['hot_share']:.0%} HOT"
               if "hot_share" in o["writes"][name] else "")
            for o in options.values()
        )]
        for name in first["writes"]
    ]
    size = [[index_name, *(f"{o['bytes'] / 2**20:.2f} MB" for o in options.values())]]
    return "\n\n".join([
        f"## {title}", table("Index", size), table("Read (server time)", reads),
        table("Write (median)", written),
    ])


def plans_text(title: str, options: dict[str, dict]) -> str:
    return "".join(
        f"{'=' * 80}\n{title}: {option}: {name}\n{'=' * 80}\n{result['plans']}\n\n"
        for option, measured in options.items()
        for name, result in measured["reads"].items()
    )


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--smoke", action="store_true", help="tiny, to check that it runs")
    parser.add_argument("--size", choices=paths.SIZES, default="stress")
    parser.add_argument("--runs", type=int, help="runs of each read and write (7)")
    parser.add_argument("--label", help="name of the result files")
    parser.add_argument("--only", choices=("list", "turns", "champion"),
                        help="one comparison (default: list and turns)")
    options = parser.parse_args(arguments)
    runs = options.runs or (1 if options.smoke else 7)
    chosen = (options.only,) if options.only else ("list", "turns")
    name = "15b-champion-indexes" if options.only == "champion" else "15b-indexes"
    label = options.label or (f"{name}-smoke" if options.smoke else name)
    size = paths.SMOKE_SIZE if options.smoke else paths.SIZES[options.size]

    # Before anything imports ``app``, which would load .env into this process.
    paths.ignore_env_file()
    server = local_db.database_url()
    outputs = [paths.OUTPUT_DIR / f"{label}.md", paths.OUTPUT_DIR / f"{label}-plans.txt"]
    if taken := [path for path in outputs if path.exists()]:
        raise SystemExit(f"{taken[0].name} already exists. Choose another --label.")
    if problem := local_db.connection_problem(server):
        raise SystemExit(f"Cannot reach the test database ({problem}).")

    paths.check_database(server)
    with local_db.temporary_database(server) as url:
        paths.check_database(url)
        local_db.migrate(url)
        engine = use_database(url).engine
        admin = create_engine(url, poolclass=NullPool)
        print(f"seeding the {size.name} size", flush=True)
        dataset = seed.Dataset(size, 15, datetime.now(timezone.utc))
        connection = admin.raw_connection()
        try:
            rows = seed.load(connection, dataset)
        finally:
            connection.close()
        with admin.begin() as connection:
            add_pending_work(connection)
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.execute(text("VACUUM ANALYZE"))  # Every table, for the planner.

        def measure(list_index: str | None, turn_index: str | None, index_name: str) -> dict:
            set_indexes(admin, list_index, turn_index)
            return {
                "bytes": index_bytes(admin, index_name),
                "reads": measure_reads(engine, readers(dataset.people), runs),
                "writes": measure_writes(admin, runs),
            }

        listed, turned, championed = {}, {}, {}
        if "list" in chosen:
            for name, statement in LIST_INDEXES.items():
                print(f"measuring {name}", flush=True)
                listed[name] = measure(statement, TURN_INDEX, "measured_list_idx")
        if "turns" in chosen:
            for name, statement in TURN_INDEXES.items():
                print(f"measuring answers {name}", flush=True)
                turned[name] = measure(
                    LIST_INDEXES["partial (user_id, created_at DESC, id DESC) completed"],
                    statement, "interview_turns_session_id_idx",
                )
        if "champion" in chosen:
            # Imports this module, and ``app`` when it measures.
            from scripts import measure_db_champion as champion

            # The list index the app has, which set_indexes would otherwise drop.
            with admin.begin() as connection:
                connection.execute(text("ALTER INDEX interview_sessions_history_idx "
                                        "RENAME TO kept_history_idx"))
            championed = champion.measure(engine, admin, dataset.people, runs, options.smoke)
        engine.dispose()
        admin.dispose()

    counts = ", ".join(f"{count:,} {table}" for table, count in rows.items())
    parts = [
        "# 15b: index options",
        f"{datetime.now(timezone.utc).date()}. {size.name} size: {counts}. Local Postgres in "
        "Docker on `tmpfs`, not Cloud SQL; synthetic data. Reads are the app's own queries "
        + ("for the champion list and one student's details, " if options.only == "champion"
           else f"for the student with {size.heavy_interviews} interviews, ")
        + f"median of {runs} runs of "
        "EXPLAIN ANALYZE. Writes are one bulk statement, rolled back, after a "
        "checkpoint and one uncounted run, so that few whole pages are logged. About "
        f"{PENDING_SHARE:.0%} of answers are waiting for a score, with up to {WAITING_REPORTS} "
        "report jobs waiting on them.",
    ]
    plans = ""
    if listed:
        parts.append(markdown("Indexes for the history list", listed, "new index"))
        plans += plans_text("list", listed)
    if turned:
        parts.append(markdown("`interview_turns_session_id_idx`", turned, "the index"))
        plans += plans_text("answers", turned)
    if championed:
        parts.append(champion.markdown(championed))
        plans += champion.plans_text(championed)
    report = "\n\n".join(parts) + "\n"
    paths.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs[0].write_text(report)
    outputs[1].write_text(plans)
    print("\n" + report)


if __name__ == "__main__":
    main()
