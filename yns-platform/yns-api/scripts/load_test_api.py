"""Load test of the API: a class finishing together, with a fake AI provider.

From yns-platform/, start the test database, then run this from yns-api/:

    docker compose -f docker-compose.test.yml up -d --wait
    .venv/bin/python -m scripts.load_test_api --label baseline

It runs the real API in a child process with one uvicorn worker. At each level
that many students finish an interview and ask for their report, while others
keep saving answers and opening their history. With --mode queue a second child
runs the real worker, a local stand-in replaces Cloud Tasks, and students wait
for their report as the web does. Everything is written to a new
database on the local test server, which is dropped at the end. Any other
database address is refused.

Results go to yns-platform/docs/benchmarks/<label>.json and .md. With
--tracing, spans go to yns-api/.local-logs/<label>.trace.jsonl.
"""

import argparse
import asyncio
import json
import os
import platform
import re
import select
import subprocess
import sys
import tempfile
from collections import deque
from contextlib import AsyncExitStack
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool

from scripts import load_test_api_queue as queue_mode
from scripts import load_test_api_results as results
from scripts import load_test_api_scenario as scenario
from scripts.load_test_api_provider import MODES, RATE_LIMITED_SHARE, SLOW_FACTOR, TASK_SECONDS
from scripts.load_test_api_server import child_environment, ignore_env_file, raise_open_files
from scripts.load_test_scoring import use_database
from tests.integration import local_db

API_DIR = Path(__file__).resolve().parents[1]
OUTPUT_DIR = API_DIR.parent / "docs" / "benchmarks"
TRACE_DIR = API_DIR / ".local-logs"
LEVELS = [0, 10, 20, 30, 40, 60, 80]
# Importing the app takes a few seconds, and so does a reply from a swamped server.
_CHILD_SECONDS = 60.0


class ApiProcess:
    """The child process serving the API. See load_test_api_server.py."""

    def __init__(self, url: URL, provider: str, seed: int, trace_file: Path | None) -> None:
        self._scratch = tempfile.TemporaryDirectory(prefix="yns-load-test-")
        self._log = Path(self._scratch.name) / "api.log"
        environment = child_environment(
            url.render_as_string(hide_password=False),
            scratch_dir=self._scratch.name,
            trace_file=str(trace_file) if trace_file else None,
        )
        with self._log.open("w") as log:
            self._process = subprocess.Popen(
                [sys.executable, "-m", "scripts.load_test_api_server",
                 "--provider", provider, "--seed", str(seed)],
                cwd=API_DIR, env=environment, text=True,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
            )

    def read(self) -> dict[str, Any]:
        ready, _, _ = select.select([self._process.stdout], [], [], _CHILD_SECONDS)
        line = self._process.stdout.readline() if ready else ""
        if not line:
            with self._log.open(errors="replace") as log:
                tail = "".join(deque(log, maxlen=20))
            raise SystemExit(f"The API process stopped answering. Its last output:\n{tail}")
        return json.loads(line)

    def ask(self, command: str) -> dict[str, Any]:
        print(command, file=self._process.stdin, flush=True)
        return self.read()

    def close(self) -> None:
        try:
            # End of input stops the server, which then writes out its last spans.
            self._process.stdin.close()
            self._process.wait(timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            self._process.kill()
            self._process.wait()
        self._scratch.cleanup()


async def run_level(
    base_url: str, events: list, students: scenario.Students, report_wait, ended: list[float]
) -> tuple:
    async with AsyncExitStack() as cleanup:
        http = await cleanup.enter_async_context(scenario.http_client(base_url))
        browsers = await scenario.open_browsers(base_url, students, cleanup)
        client = scenario.Client(http, browsers)
        waits = await scenario.run_schedule(client, events, students, report_wait, ended)
        return client.samples, waits


def _git(*arguments: str) -> str:
    done = subprocess.run(["git", *arguments], cwd=API_DIR, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else "unknown"


def describe_environment() -> dict[str, Any]:
    processor = platform.processor() or platform.machine()
    if sys.platform == "darwin":
        named = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True
        )
        processor = named.stdout.strip() or processor
    status = _git("status", "--porcelain")
    return {
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": _git("rev-parse", "--short", "HEAD"),
        "uncommitted changes": "unknown" if status == "unknown" else "yes" if status else "no",
        "machine": f"{processor}, {os.cpu_count()} CPUs, {platform.system()} {platform.machine()}",
        "Python": platform.python_version(),
    }


def parse_options(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--levels", type=int, nargs="+", default=LEVELS,
                        help="students finishing together; 0 (idle) is always run")
    parser.add_argument("--runs", type=int, default=3, help="runs at each level")
    parser.add_argument("--mode", choices=("direct", "queue"), default="direct")
    parser.add_argument("--duplicate-share", type=float, default=0.0,
                        help="queue mode: share of tasks delivered twice")
    parser.add_argument("--drop-share", type=float, default=0.0,
                        help="queue mode: share of tasks never delivered")
    parser.add_argument("--provider", choices=MODES, default="normal")
    parser.add_argument("--label", help="names the result files")
    parser.add_argument("--tracing", action="store_true", help="run the API with TRACING=file")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--warmup", type=float, default=3.0, help="seconds before the class finishes")
    parser.add_argument("--window", type=float, default=12.0,
                        help="seconds after that in which saves and history are measured")
    parser.add_argument("--spread", type=float, default=2.0, help="seconds the class takes to finish")
    parser.add_argument("--save-rate", type=float, default=5.0, help="answers saved a second")
    parser.add_argument("--history-rate", type=float, default=2.0, help="histories opened a second")
    options = parser.parse_args(arguments)
    if min(options.levels) < 0 or options.runs < 1 or options.save_rate <= 0 or options.window <= 0:
        parser.error("--levels can't be negative; --runs, --window and --save-rate must be positive")
    shares = (options.duplicate_share, options.drop_share)
    if not all(0 <= share <= 1 for share in shares):
        parser.error("--duplicate-share and --drop-share must be from 0 to 1")
    if options.mode == "direct" and any(shares):
        parser.error("--duplicate-share and --drop-share need --mode queue")
    options.levels = sorted({0, *options.levels})
    options.label = options.label or f"api-load-{datetime.now():%Y%m%d-%H%M%S}"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", options.label):
        parser.error("--label may hold letters, digits, dots, dashes and underscores")
    return options


def check_database(url: URL) -> None:
    """Refuse again just before connecting: PGHOSTADDR or PGSERVICE may have appeared since."""
    try:
        local_db.checked_url(url.render_as_string(hide_password=False))
    except local_db.UnsafeDatabaseURL as error:
        raise SystemExit(str(error)) from None


def main(arguments: list[str] | None = None) -> None:
    options = parse_options(arguments)
    open_files = raise_open_files()
    # Before anything imports ``app``, which would load .env into this process.
    ignore_env_file()
    try:
        server = local_db.database_url()
    except local_db.UnsafeDatabaseURL as error:
        raise SystemExit(str(error)) from None

    outputs = [OUTPUT_DIR / f"{options.label}.{suffix}" for suffix in ("json", "md")]
    trace_file = TRACE_DIR / f"{options.label}.trace.jsonl" if options.tracing else None
    if taken := [path for path in [*outputs, trace_file] if path and path.exists()]:
        raise SystemExit(f"{taken[0].name} already exists. Choose another --label.")
    if problem := local_db.connection_problem(server):
        raise SystemExit(
            f"Cannot reach the test database ({problem}). Start it: {local_db.START_COMMAND}"
        )
    if trace_file:
        TRACE_DIR.mkdir(exist_ok=True)
    # Read before anything is written, so the results don't count as a change.
    environment = describe_environment()
    runs: list[dict[str, Any]] = []
    total = len(options.levels) * options.runs

    with local_db.temporary_database(server) as url:
        local_db.migrate(url)
        use_database(url).dispose()
        seeding = create_engine(url, poolclass=NullPool)
        queued = options.mode == "queue"
        if queued:
            api = queue_mode.Stack(
                url, options.provider, options.seed, trace_file=trace_file,
                duplicate_share=options.duplicate_share, drop_share=options.drop_share,
            )
        else:
            api = ApiProcess(url, options.provider, options.seed, trace_file)
        report_wait = scenario.poll_for_report if queued else scenario.report_in_reply
        try:
            ready = api.read()
            base_url = f"http://127.0.0.1:{ready['port']}"
            # Whole rounds of every level, so slow drift of the machine reaches them all.
            for run in range(options.runs):
                for level in options.levels:
                    events = scenario.schedule(
                        level, seed=options.seed * 1000 + run, warmup=options.warmup,
                        window=options.window, save_rate=options.save_rate,
                        history_rate=options.history_rate, spread=options.spread,
                    )
                    check_database(url)
                    students = scenario.seed_students(
                        seeding, finishers=level,
                        savers=sum(event.kind == "save" for event in events),
                    )
                    api.ask("reset")
                    ended: list[float] = []
                    samples, waits = asyncio.run(
                        run_level(base_url, events, students, report_wait, ended)
                    )
                    summary = results.summarize_run(
                        level, samples, waits, api.ask("samples"),
                        warmup=options.warmup, window=options.window,
                        report_ends=ended if queued else None,
                    )
                    if queued:
                        summary.update(api.after_run())
                    runs.append({"run": run + 1, **summary})
                    saves = results.percentile(summary["latencies_ms"]["save"] or [0], 95)
                    failed = sum(summary["errors"]["save"].values())
                    print(
                        f"[{len(runs)}/{total}] level {level}, run {run + 1}: save p95 {saves} ms ({failed} failed), "
                        f"reports {summary['completed_reports']}/{level}, threads "
                        f"{summary['peaks']['threads_in_use']} "
                        f"(+{summary['peaks']['threads_waiting']} waiting)"
                        + (
                            f", repeats {summary['calls']['answer_repeats']}+"
                            f"{summary['calls']['report_repeats']}, "
                            f"tasks retried {summary['tasks']['retried']}" if queued else ""
                        )
                        + ("" if summary["valid"] else f" -- INVALID: {summary['invalid_reason']}")
                        + (
                            "" if summary["valid"]
                            else f" (longest ms: {summary['late_parts_ms']})"
                        ),
                        flush=True,
                    )
            queue_report = api.describe() if queued else None
        finally:
            api.close()
            seeding.dispose()

    levels = [
        results.summarize_level(level, [run for run in runs if run["level"] == level])
        for level in options.levels
    ]
    low, high = TASK_SECONDS["scoring"]
    report = {
        "label": options.label,
        "environment": environment,
        "settings": {
            "provider": options.provider,
            "provider seconds": ", ".join(
                f"{task} {low}-{high}" for task, (low, high) in TASK_SECONDS.items()
            ) + f" (slow: x{SLOW_FACTOR}; rate-limited: {RATE_LIMITED_SHARE:.0%} get a 429)",
            "scoring mode": options.mode,
            "client": "one for each student, connected before each run",
            "tracing": "file" if options.tracing else "off",
            "uvicorn workers": 1,
            "thread limit": ready["thread_limit"],
            "DB pool": ready["db_pool"],
            "open file limit": open_files,
            "seed": options.seed,
            "levels": options.levels,
            "runs per level": options.runs,
            "warm-up / window / class spread, s":
                f"{options.warmup:g} / {options.window:g} / {options.spread:g}",
            "saves / histories per second": f"{options.save_rate:g} / {options.history_rate:g}",
        },
        "stall": results.find_stall(levels),
        "levels": levels,
        "runs": runs,
    }
    if queue_report:
        report["queue"] = queue_report
        report["settings"].update({
            "uvicorn workers": "1 in the API, 1 in the worker",
            "queue": f"stand-in; {api.settings}",
            "shares delivered twice / dropped":
                f"{options.duplicate_share:g} / {options.drop_share:g}",
        })
    if trace_file:
        written = trace_file.stat().st_size if trace_file.exists() else 0
        report["settings"]["trace file"] = f".local-logs/{trace_file.name}, {written} bytes"
        if not written:
            print("Warning: tracing was on but no span was written.")
    markdown = results.to_markdown(report)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs[0].write_text(json.dumps(report, indent=1) + "\n")
    outputs[1].write_text(markdown)
    print(f"\n{markdown}\nSaved {outputs[0]} and {outputs[1].name}")


if __name__ == "__main__":
    main()
