"""What one request does to the database, and EXPLAIN for the SQL it sent.

The probe listens to the application's own engine, so the real service functions
run unchanged. Each thread fills the sample of the request it is running.
"""

import json
import re
import threading
import time
from contextlib import contextmanager
from typing import Any, Iterator

from sqlalchemy import Engine, event

_LONGEST_PLAN_LINE = 300


class Sample:
    """Times are in seconds."""

    def __init__(self, capture: bool) -> None:
        self.capture = capture
        self.statements: list[tuple[str, Any]] = []
        self.total = 0.0
        self.wait = 0.0  # for a free connection in the pool
        self.connect = 0.0  # opening a new connection, for overflow ones
        self.ping = 0.0  # pool_pre_ping
        self.database = 0.0  # statements, commits and rollbacks
        self.queries = 0
        self.rows_returned = 0
        self.response_bytes = 0
        self.held: list[float] = []  # one for each time a connection was checked out
        self.open = 0
        self.open_during_network = 0

    @property
    def python(self) -> float:
        return max(0.0, self.total - self.wait - self.connect - self.ping - self.database)


class Probe:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self._local = threading.local()
        event.listen(engine, "before_cursor_execute", self._before)
        event.listen(engine, "after_cursor_execute", self._after)
        event.listen(engine, "checkout", self._checkout)
        event.listen(engine, "checkin", self._checkin)
        dialect = engine.dialect
        for name, field in (("do_ping", "ping"), ("do_commit", "database"),
                            ("do_rollback", "database")):
            setattr(dialect, name, self._timed(getattr(dialect, name), field))
        self.attach_pool()

    def attach_pool(self) -> None:
        """Call again after ``engine.dispose()``, which makes a new pool."""
        pool = self.engine.pool
        create, get = pool._create_connection, pool._do_get
        local = self._local

        def timed_get() -> Any:
            sample = self.sample
            # QueuePool._do_get can call itself, which would count the time twice.
            if sample is None or getattr(local, "getting", False):
                return get()
            local.getting = True
            connected = sample.connect
            start = time.perf_counter()
            try:
                return get()
            finally:
                local.getting = False
                sample.wait += time.perf_counter() - start - (sample.connect - connected)

        pool._create_connection = self._timed(create, "connect")
        pool._do_get = timed_get

    @property
    def sample(self) -> Sample | None:
        return getattr(self._local, "sample", None)

    @contextmanager
    def request(self, capture: bool = False) -> Iterator[Sample]:
        sample = Sample(capture)
        self._local.sample = sample
        start = time.perf_counter()
        try:
            yield sample
        finally:
            sample.total = time.perf_counter() - start
            self._local.sample = None

    def network_call(self) -> None:
        """Call where the code would be waiting on another service."""
        if sample := self.sample:
            sample.open_during_network = max(sample.open_during_network, sample.open)

    def _timed(self, function: Any, field: str) -> Any:
        def timed(*arguments: Any) -> Any:
            sample = self.sample
            # Opening a connection can roll back, which is already inside the connect time.
            if sample is None or getattr(self._local, "timing", False):
                return function(*arguments)
            self._local.timing = True
            start = time.perf_counter()
            try:
                return function(*arguments)
            finally:
                self._local.timing = False
                setattr(sample, field, getattr(sample, field) + time.perf_counter() - start)

        return timed

    def _before(self, *_arguments: Any) -> None:
        self._local.started = time.perf_counter()

    def _after(self, _connection, cursor, statement, parameters, *_arguments: Any) -> None:
        if (sample := self.sample) and not getattr(self._local, "timing", False):
            sample.database += time.perf_counter() - self._local.started
            sample.queries += 1
            # Only a statement that returns rows has a description.
            if cursor.description is not None:
                sample.rows_returned += max(0, cursor.rowcount)
            if sample.capture:
                sample.statements.append((statement, parameters))

    def _checkout(self, _dbapi_connection, record, _proxy) -> None:
        if sample := self.sample:
            sample.open += 1
            record.info["probe_checked_out"] = time.perf_counter()

    def _checkin(self, _dbapi_connection, record) -> None:
        sample = self.sample
        if sample and (since := record.info.pop("probe_checked_out", None)) is not None:
            sample.open -= 1
            sample.held.append(time.perf_counter() - since)


def rows_read(node: dict[str, Any]) -> int:
    """Table rows the plan visited, including those its filters then dropped."""
    total = 0
    if "Relation Name" in node:
        each = (
            node.get("Actual Rows", 0)
            + node.get("Rows Removed by Filter", 0)
            + node.get("Rows Removed by Index Recheck", 0)
        )
        total = round(each * node.get("Actual Loops", 1))
    return total + sum(rows_read(child) for child in node.get("Plans", []))


_PLACEHOLDER = r"%\([^)]+\)s(?:::\w+)?"


def statement_key(statement: str) -> str:
    """The same for two statements that differ only in how long a list of values is."""
    return re.sub(rf"{_PLACEHOLDER}(?:,\s*{_PLACEHOLDER})*", "?", statement)


def shorten_sql(statement: str) -> str:
    """Collapse a long list of placeholders, such as an IN with thousands of ids."""
    return re.sub(
        rf"({_PLACEHOLDER})(?:,\s*{_PLACEHOLDER}){{5,}}",
        lambda match: f"{match[1]}, … {match[0].count('%(')} values",
        statement,
    )


def shorten_plan(plan: str) -> str:
    return "\n".join(
        line if len(line) <= _LONGEST_PLAN_LINE else line[:_LONGEST_PLAN_LINE] + " …"
        for line in plan.splitlines()
    )


# The parts of a plan node worth reading, in the order they are shown.
_DETAILS = (
    "Index Cond", "Recheck Cond", "Hash Cond", "Join Filter", "Filter", "Rows Removed by Filter",
    "Rows Removed by Index Recheck", "Sort Key", "Sort Method", "Heap Fetches",
    "Shared Hit Blocks", "Shared Read Blocks",
)


def plan_shape(node: dict[str, Any]) -> tuple:
    """Which steps a plan takes, leaving out its counts and times."""
    return (
        node.get("Node Type"), node.get("Relation Name"), node.get("Index Name"),
        tuple(plan_shape(child) for child in node.get("Plans", [])),
    )


def plan_text(node: dict[str, Any], depth: int = 0) -> str:
    """A JSON plan as indented lines, so the text comes from the run that was counted."""
    name = node.get("Node Type", "?")
    if "Index Name" in node:
        name += f" using {node['Index Name']}"
    if "Relation Name" in node:
        name += f" on {node['Relation Name']}"
    indent = "  " * depth
    lines = [
        f"{indent}{name} (actual time={node.get('Actual Total Time', 0)} ms, "
        f"rows={node.get('Actual Rows', 0)}, loops={node.get('Actual Loops', 1)})"
    ]
    lines += [
        f"{indent}    {key}: {json.dumps(node[key])}" for key in _DETAILS if key in node
    ]
    lines += [plan_text(child, depth + 1) for child in node.get("Plans", [])]
    return "\n".join(lines)


def explain(connection: Any, statements: list[tuple[str, Any]]) -> dict[str, Any]:
    """EXPLAIN (ANALYZE, BUFFERS) every read a request made, through psycopg2.

    Totals cover all of them. For each different statement the text holds the
    plan of its slowest run.
    """
    result = {"rows_read": 0, "server_ms": 0.0, "buffers_hit": 0, "buffers_read": 0}
    runs: dict[str, list[tuple[float, dict, str]]] = {}
    with connection.cursor() as cursor:
        for statement, parameters in statements:
            # ANALYZE runs the statement, so only reads are explained.
            if not statement.lstrip().upper().startswith(("SELECT", "WITH")):
                continue
            cursor.execute(
                f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {statement}", parameters or None
            )
            report = cursor.fetchone()[0][0]
            top = report["Plan"]
            took = report["Planning Time"] + report["Execution Time"]
            result["rows_read"] += rows_read(top)
            result["server_ms"] += took
            result["buffers_hit"] += top.get("Shared Hit Blocks", 0)
            result["buffers_read"] += top.get("Shared Read Blocks", 0)
            runs.setdefault(statement_key(statement), []).append((took, top, statement))
    connection.rollback()
    texts = []
    for ran in runs.values():
        took, slowest, statement = max(ran, key=lambda run: run[0])
        shapes = len({plan_shape(plan) for _, plan, _ in ran})
        note = f"; the runs used {shapes} different plan shapes" if shapes > 1 else ""
        texts.append(
            f"-- run {len(ran)} time(s) a request; slowest shown, {took:.2f} ms{note}\n"
            f"{shorten_sql(statement)}\n\n{shorten_plan(plan_text(slowest))}"
        )
    result["plans"] = "\n\n".join(texts)
    return result
