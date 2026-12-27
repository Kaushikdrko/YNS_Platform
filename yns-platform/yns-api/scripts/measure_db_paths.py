"""How long the database paths take as the data grows (engineering plan, 15a).

From yns-platform/, start the test database, then run this from yns-api/:

    docker compose -f docker-compose.test.yml up -d --wait
    .venv/bin/python -m scripts.measure_db_paths --smoke  # about 1 minute (provisional)
    .venv/bin/python -m scripts.measure_db_paths          # 5 to 10 minutes (provisional)

It calls the real service functions for the history list, history search,
dashboard statistics, champion student list and speech polling. Everything is
written to a new database on the local test server, which is dropped at the end.
Any other database address is refused. Results go to
yns-platform/docs/benchmarks/<label>.json, .md and -plans.txt.
"""

import argparse
import importlib
import os
import platform
import subprocess
import sys
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from itertools import cycle
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, NamedTuple

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool

from scripts import measure_db_report as report
from scripts import measure_db_seed as seed
from scripts.load_test_scoring import use_database
from scripts.measure_db_probe import Probe, Sample, explain
from tests.integration import local_db

# Nothing from ``app`` is imported up here: see main().

API_DIR = Path(__file__).resolve().parents[1]
OUTPUT_DIR = API_DIR.parent / "docs" / "benchmarks"
SIZES = {
    "realistic": seed.Size("realistic", students=100, interviews=20, heavy_interviews=200),
    "stress": seed.Size("stress", students=1000, interviews=50, heavy_interviews=500),
}
SMOKE_SIZE = seed.Size("smoke", students=25, interviews=4, heavy_interviews=100)
TIME_ZONE = "America/Chicago"
# In no seeded text: the words there are letters only.
NO_MATCH = "no match 0451"


class MeasuredPath(NamedTuple):
    name: str
    # Given the request's number, makes one request and returns the response as JSON.
    call: Callable[[int], str]


def ignore_env_file() -> None:
    """Keep ``app.config`` from reading ``.env``, which points at staging."""
    import dotenv

    dotenv.load_dotenv = lambda *_args, **_kwargs: False


def check_database(url: URL) -> None:
    """Refuse again just before connecting: PGHOSTADDR or PGSERVICE may have appeared since."""
    try:
        local_db.checked_url(url.render_as_string(hide_password=False))
    except local_db.UnsafeDatabaseURL as error:
        raise SystemExit(str(error)) from None


def service_paths(probe: Probe, people: seed.People) -> list[MeasuredPath]:
    """The real endpoint and service functions, as the API would call them."""
    from app.api.champion import domain
    from app.api.champion import service as champion
    from app.database import SessionLocal

    sessions = importlib.import_module("app.api.sessions.router")
    speech = importlib.import_module("app.api.speech.router")

    def still_running(_operation: str) -> SimpleNamespace:
        # Stands in for Google, which the run must not reach.
        probe.network_call()
        return SimpleNamespace(done=False, transcript=None)

    speech.poll_transcription = still_running

    def history(
        user: Callable[[int], str], query: str | None, cursor: str | None = None
    ) -> Callable[[int], str]:
        # Every argument, because FastAPI is not here to fill in the defaults.
        return lambda n: sessions.list_sessions(
            q=query, limit=20, cursor=cursor, session_type=None, user_id=user(n)
        ).model_dump_json()

    def deep_cursor() -> str | None:
        """Where the heavy student's list continues, a page or so from its end."""
        cursor = None
        for _ in range(people.heavy_interviews // 50 - 1):
            cursor = sessions.list_sessions(
                q=None, limit=50, cursor=cursor, session_type=None, user_id=people.heavy
            ).next_cursor
        return cursor

    def stats(user: Callable[[int], str]) -> Callable[[int], str]:
        return lambda n: sessions.get_dashboard_stats(
            time_zone=TIME_ZONE, user_id=user(n)
        ).model_dump_json()

    def champion_list(_n: int) -> str:
        # Closed after serializing, as the API's get_db does.
        with SessionLocal() as db:
            return champion.list_students(
                db, search=None, status=domain.DEFAULT_STATUS, range_key=domain.DEFAULT_RANGE,
                sort_by=domain.DEFAULT_SORT_BY, sort_order=domain.DEFAULT_SORT_ORDER,
                page=1, page_size=domain.DEFAULT_PAGE_SIZE,
            ).model_dump_json(by_alias=True)

    def poll(jobs: list[seed.Job]) -> Callable[[int], str]:
        def call(n: int) -> str:
            job = jobs[n % len(jobs)]
            with SessionLocal() as db:
                return speech.get_transcription(
                    uuid.UUID(job.session_id), uuid.UUID(job.job_id), user_id=job.user_id, db=db
                ).model_dump_json()

        return call

    def typical(n: int) -> str:
        return people.typical[n % len(people.typical)]

    def heavy(_n: int) -> str:
        return people.heavy

    paths = [
        MeasuredPath("history list, typical", history(typical, None)),
        MeasuredPath("history list, heavy", history(heavy, None)),
        MeasuredPath("history search, typical", history(typical, seed.SEARCH_WORD)),
        MeasuredPath("history search, heavy", history(heavy, seed.SEARCH_WORD)),
        MeasuredPath("dashboard stats, typical", stats(typical)),
        MeasuredPath("dashboard stats, heavy", stats(heavy)),
        MeasuredPath("champion list", champion_list),
        MeasuredPath("history list, heavy, deep page", history(heavy, None, deep_cursor())),
        # The worst case: it cannot stop early, so it reads every interview and answer.
        MeasuredPath("history search, heavy, no match", history(heavy, NO_MATCH)),
    ]
    if people.completed_jobs:
        paths.append(MeasuredPath("speech poll, finished", poll(people.completed_jobs)))
    if people.processing_jobs:
        paths.append(MeasuredPath("speech poll, running", poll(people.processing_jobs)))
    return paths


def run_requests(
    probe: Probe, path: MeasuredPath, requests: int, at_once: int
) -> tuple[list[Sample], Counter]:
    """Make ``requests`` calls, ``at_once`` in flight. Failed calls are counted, not timed."""
    errors: Counter = Counter()

    def one(number: int) -> Sample | None:
        try:
            with probe.request() as sample:
                response = path.call(number)
            sample.response_bytes = len(response.encode())
        except Exception as error:  # A pool timeout is a result, not a reason to stop.
            errors[type(error).__name__] += 1
            return None
        return sample

    with ThreadPoolExecutor(at_once) as pool:
        samples = [sample for sample in pool.map(one, range(requests)) if sample]
    return samples, errors


def index_counts(url: URL) -> dict[str, dict[str, int]]:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        rows = connection.execute(text(
            "SELECT indexrelname, idx_scan, pg_relation_size(indexrelid) AS bytes "
            "FROM pg_stat_user_indexes WHERE relname = 'interview_turns' ORDER BY 1"
        )).all()
    engine.dispose()
    return {name: {"scans": scans, "bytes": size} for name, scans, size in rows}


def flush_pool_stats(engine: Engine) -> None:
    """Make the pool's open backends report their counts, without closing them.

    Overflow backends report when they close.
    """
    connections = [engine.connect() for _ in range(engine.pool.checkedin())]
    for connection in connections:
        connection.execute(text("SELECT pg_stat_force_next_flush()"))
        connection.commit()
        connection.close()


def settled_index_counts(probe: Probe, url: URL) -> dict[str, dict[str, int]]:
    flush_pool_stats(probe.engine)
    time.sleep(1)
    return index_counts(url)


def warmup_requests(at_once: int) -> int:
    return max(20, at_once * 2)


def measure_path(
    probe: Probe, url: URL, path: MeasuredPath, options: argparse.Namespace
) -> tuple[dict[str, Any], dict[str, int]]:
    """One path's results, and how often each index was scanned while measuring it."""
    with probe.request(capture=True) as captured:
        path.call(0)
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.raw_connection()
    try:
        plan = explain(connection, captured.statements)
    finally:
        connection.close()
        engine.dispose()

    # Fills the pool and the caches. The pool stays as it is from here on.
    run_requests(probe, path, warmup_requests(options.at_once), options.at_once)
    before = settled_index_counts(probe, url)
    alone, alone_errors = run_requests(probe, path, options.alone, 1)
    many, many_errors = run_requests(probe, path, options.requests, options.at_once)
    after = settled_index_counts(probe, url)
    if not alone:
        raise SystemExit(f"Every single request to {path.name} failed: {dict(alone_errors)}")
    result = {
        "name": path.name,
        "response_bytes": report.response_sizes(alone + many),
        "alone": report.summarize(alone),
        "many": report.summarize(many),
        "errors": dict(alone_errors + many_errors),
        "explain": plan,
    }
    scans = {name: after[name]["scans"] - before[name]["scans"] for name in after}
    return result, scans


def measure_size(
    probe: Probe, url: URL, size: seed.Size, options: argparse.Namespace
) -> dict[str, Any]:
    print(f"\n{size.name}: seeding {size.students:,} students", flush=True)
    start = time.monotonic()
    dataset = seed.Dataset(
        size, options.seed, datetime.now(timezone.utc), typical=options.requests
    )
    engine = create_engine(url, poolclass=NullPool)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {', '.join(seed.TABLES)} CASCADE"))
    connection = engine.raw_connection()
    try:
        rows = seed.load(connection, dataset)
    finally:
        connection.close()
    print("  VACUUM ANALYZE", flush=True)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("VACUUM ANALYZE"))
        database_bytes = connection.scalar(text("SELECT pg_database_size(current_database())"))
    engine.dispose()
    print(f"  ready in {time.monotonic() - start:.0f} s", flush=True)

    results, scans = [], {}
    for path in service_paths(probe, dataset.people):
        print(f"  measuring {path.name}", end="", flush=True)
        start = time.monotonic()
        result, scans[path.name] = measure_path(probe, url, path, options)
        results.append(result)
        p95 = result["many"].get("total", {}).get("p95", "–")
        print(f": p95 {p95} ms ({time.monotonic() - start:.0f} s)", flush=True)

    indexes = [
        {
            "name": name, "bytes": counts["bytes"],
            "scans": {path: counted.get(name, 0) for path, counted in scans.items()},
        }
        for name, counts in index_counts(url).items()
    ]
    return {
        "name": size.name, "students": size.students, "interviews": size.interviews,
        "heavy_interviews": size.heavy_interviews, "rows": rows,
        "typical_students": len(dataset.people.typical),
        "database_bytes": database_bytes, "paths": results, "indexes": indexes,
    }


def _command(*arguments: str) -> str:
    done = subprocess.run(arguments, cwd=API_DIR, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def describe_environment(url: URL, options: argparse.Namespace) -> dict[str, Any]:
    processor = platform.processor() or platform.machine()
    if sys.platform == "darwin":
        processor = _command("sysctl", "-n", "machdep.cpu.brand_string") or processor
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        version = connection.scalar(text("SELECT version()"))
        settings = ", ".join(
            f"{name} {connection.scalar(text(f'SHOW {name}'))}"
            for name in ("shared_buffers", "work_mem", "max_parallel_workers_per_gather", "jit")
        )
    engine.dispose()
    commit = _command("git", "rev-parse", "--short", "HEAD") or "unknown"
    changed = " with uncommitted changes" if _command("git", "status", "--porcelain") else ""
    return {
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": commit + changed,
        "machine": f"{processor}, {os.cpu_count()} CPUs, {platform.system()} {platform.machine()}",
        "Python": platform.python_version(),
        "Postgres": version,
        "Postgres settings": settings,
        "requests at once": options.at_once,
        "requests per path": options.requests,
        "one-at-a-time requests": options.alone,
        "warmup": f"{warmup_requests(options.at_once)} untimed requests, "
                  f"{options.at_once} at once, before each path",
        "seed": options.seed,
    }


def parse_options(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--smoke", action="store_true",
                        help="a tiny dataset and few requests, to check that it runs")
    parser.add_argument("--sizes", nargs="+", choices=SIZES, default=list(SIZES))
    parser.add_argument("--requests", type=int, help="at once requests per path (200)")
    parser.add_argument("--alone", type=int, help="one-at-a-time requests per path (30)")
    parser.add_argument("--at-once", type=int, default=20)
    parser.add_argument("--seed", type=int, default=15)
    parser.add_argument("--label", help="name of the result files")
    options = parser.parse_args(arguments)
    options.requests = options.requests or (40 if options.smoke else 200)
    options.alone = options.alone or (5 if options.smoke else 30)
    options.label = options.label or ("15a-smoke" if options.smoke else "15a-db-paths")
    return options


def main(arguments: list[str] | None = None) -> None:
    options = parse_options(arguments)
    # Before anything imports ``app``, which would load .env into this process.
    ignore_env_file()
    try:
        server = local_db.database_url()
    except local_db.UnsafeDatabaseURL as error:
        raise SystemExit(str(error)) from None
    taken = [p for p in report.output_paths(OUTPUT_DIR, options.label) if p.exists()]
    if taken:
        raise SystemExit(f"{taken[0].name} already exists. Choose another --label.")
    if problem := local_db.connection_problem(server):
        raise SystemExit(
            f"Cannot reach the test database ({problem}). Start it: {local_db.START_COMMAND}"
        )

    check_database(server)
    with local_db.temporary_database(server) as url:
        check_database(url)
        local_db.migrate(url)
        probe = Probe(use_database(url))
        results = {"environment": describe_environment(url, options), "sizes": []}
        sizes = [SMOKE_SIZE] if options.smoke else [SIZES[name] for name in options.sizes]
        for size in sizes:
            results["sizes"].append(measure_size(probe, url, size, options))
            # After each size, so a failure in a later one keeps the earlier results.
            written = report.write(OUTPUT_DIR, options.label, results)
        probe.engine.dispose()
    print("\n" + report.markdown(results))
    print("Written: " + ", ".join(str(path) for path in written))


if __name__ == "__main__":
    main()
