"""The parts of scripts/measure_db_paths.py that need no Postgres."""

import argparse
import json
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import QueuePool

from app import models
from app.core.schemas.evaluation import TurnEvaluation
from app.core.schemas.session import SessionPlan
from scripts import measure_db_paths as measure
from scripts import measure_db_report as report
from scripts import measure_db_seed as seed
from scripts.measure_db_probe import Probe, Sample, explain, rows_read, shorten_sql

API_DIR = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
SIZE = seed.Size("tiny", students=30, interviews=3, heavy_interviews=40)


def generate():
    dataset = seed.Dataset(SIZE, 1, NOW)
    rows = {table: [] for table in seed.TABLES}
    for batch in dataset.batches():
        for table, added in batch.items():
            rows[table].extend(dict(zip(seed.COLUMNS[table], row, strict=True)) for row in added)
    return dataset, rows


def test_seeded_rows_fit_the_models():
    dataset, rows = generate()
    for table, seeded in rows.items():
        columns = models.AppUser.metadata.tables[table].columns
        required = {
            c.name for c in columns
            if not c.nullable and c.server_default is None and c.default is None
        }
        assert seeded, table
        assert required <= set(seed.COLUMNS[table]) <= {c.name for c in columns}
    SessionPlan.model_validate(rows["interview_sessions"][0]["session_plan"])
    for turn in rows["interview_turns"]:
        TurnEvaluation.model_validate(turn["evaluation"])
    assert len({turn["answer_text"] for turn in rows["interview_turns"]}) > 500
    assert any(seed.SEARCH_WORD in turn["answer_text"] for turn in rows["interview_turns"])


def test_one_student_has_more_interviews_spread_among_the_others():
    dataset, rows = generate()
    owners = [session["user_id"] for session in rows["interview_sessions"]]
    heavy = dataset.people.heavy
    assert len(owners) == 29 * 3 + 40
    assert owners.count(heavy) == 40
    assert heavy not in dataset.people.typical
    assert all(owners.count(user) == 3 for user in dataset.people.typical)
    # Not stored together, which would make reading them unrealistically cheap.
    assert sum(a == b == heavy for a, b in zip(owners, owners[1:])) < 30
    assert len(rows["interview_turns"]) == len(owners) * seed.QUESTIONS_PER_INTERVIEW
    assert dataset.people.completed_jobs and dataset.people.processing_jobs
    assert generate()[1] == rows


def test_copy_text_escapes_what_would_break_a_line():
    line = seed.copy_lines([("a\tb\nc\\d\r", None, True, 3, {"q": 'say "x"\n'})])
    fields = line.removesuffix("\n").split("\t")
    assert fields[:4] == [r"a\tb\nc\\d\r", r"\N", "t", "3"]
    assert "\n" not in fields[4]
    assert json.loads(fields[4].replace("\\\\", "\\")) == {"q": 'say "x"\n'}


def test_probe_separates_waiting_statements_and_holding(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'probe.db'}", poolclass=QueuePool, pool_pre_ping=True,
        pool_size=1, max_overflow=1,
    )
    probe = Probe(engine)
    for _ in range(2):  # The second pass uses the pool made by dispose().
        with probe.request(capture=True) as sample:
            with engine.connect() as first, engine.connect() as second:
                probe.network_call()
                first.execute(text("SELECT 1"))
                second.execute(text("SELECT 2"))
        assert sample.queries == 2
        assert len(sample.held) == 2
        assert sample.open == 0 and sample.open_during_network == 2
        assert sample.connect > 0 and sample.database > 0
        assert sample.total >= sample.wait + sample.connect + sample.ping + sample.database
        assert [statement for statement, _ in sample.statements] == ["SELECT 1", "SELECT 2"]
        engine.dispose()
        probe.attach_pool()
    with engine.connect() as connection:  # Outside a request nothing is recorded.
        connection.execute(text("SELECT 3"))
    assert probe.sample is None


def test_rows_read_counts_table_scans_with_their_loops_and_filtered_rows():
    plan = {
        "Node Type": "Nested Loop", "Actual Rows": 500, "Actual Loops": 1,
        "Plans": [
            {"Relation Name": "a", "Actual Rows": 10, "Rows Removed by Filter": 5,
             "Actual Loops": 1},
            {"Relation Name": "b", "Actual Rows": 2.5, "Actual Loops": 10},
        ],
    }
    assert rows_read(plan) == 40


def fake_explain(plans):
    """A psycopg2 connection whose EXPLAIN of a statement depends on its parameters."""
    executed = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_exit):
            return False

        def execute(self, sql, parameters):
            executed.append(sql)
            self.node, self.ms = plans[parameters["batch"]]

        def fetchone(self):
            return [[{"Plan": self.node, "Planning Time": 0.0, "Execution Time": self.ms}]]

    class Connection:
        def cursor(self):
            return Cursor()

        def rollback(self):
            pass

    return Connection(), executed


def scan(kind, rows):
    return {"Node Type": kind, "Relation Name": "t", "Actual Rows": rows, "Actual Loops": 1}


def test_explain_shows_the_slowest_run_of_each_statement_and_runs_only_reads():
    connection, executed = fake_explain({
        1: (scan("Index Scan", 7), 2.0), 2: (scan("Seq Scan", 500), 9.0),
    })
    sql = "SELECT * FROM t WHERE batch = %(batch)s"

    result = explain(connection, [
        (sql, {"batch": 1}), (sql, {"batch": 2}), ("UPDATE t SET a = 1", {}),
    ])

    assert result["rows_read"] == 507 and result["server_ms"] == 11.0
    assert len(executed) == 2  # One execution each gives both the totals and the text.
    assert "run 2 time(s) a request; slowest shown, 9.00 ms" in result["plans"]
    assert "2 different plan shapes" in result["plans"]
    assert "Seq Scan on t" in result["plans"] and "rows=500" in result["plans"]
    assert "Index Scan" not in result["plans"]


def test_batches_of_different_lengths_are_one_statement():
    connection, _ = fake_explain({1: (scan("Index Scan", 500), 9.0), 2: (scan("Seq Scan", 3), 2.0)})
    full = ", ".join(f"%(id_{n})s::UUID" for n in range(500))
    rest = ", ".join(f"%(id_{n})s::UUID" for n in range(3))

    result = explain(connection, [
        (f"SELECT * FROM t WHERE id IN ({full})", {"batch": 1}),
        (f"SELECT * FROM t WHERE id IN ({rest})", {"batch": 2}),
    ])

    assert "run 2 time(s) a request; slowest shown, 9.00 ms" in result["plans"]
    assert "2 different plan shapes" in result["plans"]
    assert "… 500 values" in result["plans"]


def test_long_placeholder_lists_are_shortened():
    placeholders = ", ".join(f"%(id_1_{n})s::UUID" for n in range(1, 501))
    assert shorten_sql(f"WHERE id IN ({placeholders})") == (
        "WHERE id IN (%(id_1_1)s::UUID, … 500 values)"
    )


def sqlite_pool(tmp_path, **options):
    return create_engine(
        f"sqlite:///{tmp_path / 'pool.db'}", poolclass=QueuePool,
        connect_args={"check_same_thread": False}, **options,
    )


def test_a_second_thread_records_its_wait_for_the_only_connection(tmp_path):
    engine = sqlite_pool(tmp_path, pool_size=1, max_overflow=0)
    probe = Probe(engine)
    with engine.connect():
        pass  # Opened already, so the second thread only waits.
    held, samples = threading.Event(), []

    def second():
        held.wait()
        with probe.request() as sample:
            with engine.connect():
                pass
        samples.append(sample)

    thread = threading.Thread(target=second)
    thread.start()
    with engine.connect():
        held.set()
        time.sleep(0.2)
    thread.join()

    assert samples[0].wait > 0.1
    assert samples[0].connect == 0


def test_a_rollback_while_connecting_is_counted_once(tmp_path):
    engine = sqlite_pool(tmp_path)
    with engine.connect():
        pass  # SQLAlchemy's first-connection setup is over.
    engine.dispose()
    rollback = engine.dialect.do_rollback

    def slow_rollback(connection):
        time.sleep(0.1)
        rollback(connection)

    engine.dialect.do_rollback = slow_rollback
    event.listen(engine, "connect", lambda connection, _record: engine.dialect.do_rollback(connection))
    probe = Probe(engine)

    with probe.request() as sample:
        with engine.connect():
            pass

    assert sample.connect >= 0.1
    assert sample.database < 0.18  # Only the rollback made when the connection is returned.
    assert sample.connect + sample.database + sample.ping + sample.wait <= sample.total


def test_the_pool_is_warm_and_counted_from_after_the_warmup(tmp_path, monkeypatch):
    engine = sqlite_pool(tmp_path)
    probe = Probe(engine)
    log, in_flight = [], []
    together = threading.Barrier(4)

    def call(_number):
        with engine.connect():
            if len(log) == 0 or log[-1] != "count":
                in_flight.append(engine.pool.checkedout())
            if "count" not in log and len(in_flight) > 1:
                try:
                    together.wait(timeout=0.2)
                except threading.BrokenBarrierError:
                    pass
        log.append("call")
        return "{}"

    def counts(_url):
        log.append("count")
        log.append(f"pooled {engine.pool.checkedin()}")
        return {"i": {"scans": log.count("call"), "bytes": 0}}

    monkeypatch.setattr(measure, "create_engine", lambda *_a, **_k: MagicMock())
    monkeypatch.setattr(measure, "explain", lambda *_a: {})
    monkeypatch.setattr(measure, "flush_pool_stats", lambda _engine: None)
    monkeypatch.setattr(measure, "index_counts", counts)
    monkeypatch.setattr(measure.time, "sleep", lambda _seconds: None)
    options = argparse.Namespace(at_once=4, alone=2, requests=8)

    _, scans = measure.measure_path(probe, None, measure.MeasuredPath("x", call), options)

    first = log.index("count")
    assert log[:first].count("call") == 1 + measure.warmup_requests(4)  # Capture, then warmup.
    assert max(in_flight) == 4
    assert int(log[first + 1].split()[1]) >= 4  # Still open: the pool was not thrown away.
    assert scans == {"i": 2 + 8}


def test_typical_requests_use_as_many_students_as_there_are():
    assert len(seed.Dataset(SIZE, 1, NOW, typical=25).people.typical) == 25
    assert len(seed.Dataset(SIZE, 1, NOW, typical=200).people.typical) == 29


def test_an_occasional_reconnect_shows_in_the_connect_column():
    samples = [Sample(capture=False) for _ in range(10)]
    samples[0].connect = samples[0].total = 0.1

    assert report.summarize(samples)["connect_ms"] == 10.0


def test_the_run_spreads_typical_requests_over_as_many_students(monkeypatch):
    monkeypatch.setattr(measure, "create_engine", lambda *_a, **_k: MagicMock())
    monkeypatch.setattr(seed, "load", lambda *_a: {})
    monkeypatch.setattr(measure, "service_paths", lambda *_a: [])
    monkeypatch.setattr(measure, "index_counts", lambda _url: {})
    options = argparse.Namespace(seed=1, requests=25)  # More than the default of 20 students.

    result = measure.measure_size(None, None, SIZE, options)

    assert result["typical_students"] == 25


def test_response_sizes_come_from_the_timed_requests():
    probe = Probe(create_engine("sqlite://", poolclass=QueuePool))
    path = measure.MeasuredPath("x", lambda n: "a" * (n + 1))
    samples, _ = measure.run_requests(probe, path, 5, 2)
    assert report.response_sizes(samples) == {"p50": 3, "max": 5}


def test_report_and_files(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'r.db'}", poolclass=QueuePool)
    probe = Probe(engine)
    path = measure.MeasuredPath("list", lambda _n: "{}")
    samples, errors = measure.run_requests(probe, path, 10, 4)
    assert len(samples) == 10 and not errors
    size = {
        "name": "tiny", "students": 1, "interviews": 1, "heavy_interviews": 2,
        "typical_students": 1,
        "rows": {"app_users": 1}, "database_bytes": 1,
        "indexes": [{"name": "i", "bytes": 1, "scans": {"list": 3}}],
        "paths": [{
            "name": "list", "response_bytes": {"p50": 2, "max": 2}, "errors": {},
            "alone": report.summarize(samples), "many": report.summarize(samples),
            "explain": {"rows_read": 1, "server_ms": 1.0, "plans": "Seq Scan"},
        }],
    }
    results = {"environment": {"requests at once": 4}, "sizes": [size]}
    written = report.write(tmp_path, "label", results)
    assert "Seq Scan" not in written[0].read_text() and "Seq Scan" in written[2].read_text()
    assert "| list |" in written[1].read_text()


def test_failed_requests_are_counted():
    probe = Probe(create_engine("sqlite://", poolclass=QueuePool))

    def fail(_n):
        raise TimeoutError

    samples, errors = measure.run_requests(probe, measure.MeasuredPath("x", fail), 3, 2)
    assert samples == [] and errors == {"TimeoutError": 3}
    assert report.summarize(samples) == {"requests": 0}


@pytest.mark.parametrize("url", [
    "postgresql+psycopg2://u:p@db.example.com:55432/x",
    "postgresql+psycopg2://u:p@127.0.0.1:5432/x",
])
def test_other_databases_are_refused(url, monkeypatch):
    monkeypatch.setenv("TEST_DATABASE_URL", url)
    monkeypatch.setattr(measure, "ignore_env_file", lambda: None)
    with pytest.raises(SystemExit, match="only run against"):
        measure.main([])


def test_importing_the_script_does_not_import_app():
    code = "import sys, scripts.measure_db_paths; assert not any(m == 'app' or m.startswith('app.') for m in sys.modules)"
    subprocess.run([sys.executable, "-c", code], cwd=API_DIR, check=True)
