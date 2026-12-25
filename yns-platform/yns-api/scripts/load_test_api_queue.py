"""Queue mode, seen from the parent: the API, the worker and the stand-in queue.

``Stack`` answers ``read``, ``ask`` and ``close`` as the direct mode's ``ApiProcess``
does, so the load test drives either.
"""

import json
import queue as queues
import subprocess
import sys
import tempfile
import threading
from collections import deque
from pathlib import Path
from typing import Any, Callable

from sqlalchemy.engine import URL

from scripts.load_test_api_results import count_provider_calls
from scripts.load_test_api_server import child_environment
from scripts.load_test_api_tasks import SOURCE, TaskQueue, read_queue_settings

API_DIR = Path(__file__).resolve().parents[1]
_MODULES = {"api": "scripts.load_test_api_server", "worker": "scripts.load_test_api_worker"}
# Importing the app takes a few seconds, and so does a reply from a swamped server.
_CHILD_SECONDS = 60.0
# The longest a task can still be retrying after its report: every backoff in turn.
DRAIN_SECONDS = 400.0


class Child:
    """One server process. A thread reads its lines, so it never blocks on a full pipe."""

    def __init__(
        self, role: str, url: URL, *, provider: str, seed: int,
        on_message: Callable[[dict[str, Any]], bool],
        gemini_cap: int | None = None, trace_file: Path | None = None, hold: str | None = None,
    ) -> None:
        """``on_message`` returns True for a line that is not a reply to ``ask``."""
        self.role = role
        self._on_message = on_message
        self._replies: queues.Queue = queues.Queue()
        self._scratch = tempfile.TemporaryDirectory(prefix="yns-load-test-")
        self._log = Path(self._scratch.name) / f"{role}.log"
        environment = child_environment(
            url.render_as_string(hide_password=False), scratch_dir=self._scratch.name,
            trace_file=str(trace_file) if trace_file else None,
            queue=True, gemini_cap=gemini_cap,
        )
        command = [sys.executable, "-m", _MODULES[role], "--queue",
                   "--provider", provider, "--seed", str(seed)]
        if hold:
            command += ["--hold", hold]
        with self._log.open("w") as log:
            self._process = subprocess.Popen(
                command, cwd=API_DIR, env=environment, text=True,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
            )
        self._reader = threading.Thread(target=self._read_lines, daemon=True)
        self._reader.start()

    def _read_lines(self) -> None:
        for line in self._process.stdout:
            # A killed process can leave half a line.
            if not line.endswith("\n"):
                break
            message = json.loads(line)
            if not self._on_message(message):
                self._replies.put(message)
        self._replies.put(None)

    def read(self) -> dict[str, Any]:
        try:
            reply = self._replies.get(timeout=_CHILD_SECONDS)
        except queues.Empty:
            reply = None
        if reply is None:
            with self._log.open(errors="replace") as log:
                tail = "".join(deque(log, maxlen=20))
            raise SystemExit(f"The {self.role} process stopped answering. Its last output:\n{tail}")
        return reply

    def ask(self, command: str) -> dict[str, Any]:
        print(command, file=self._process.stdin, flush=True)
        return self.read()

    def kill(self) -> None:
        """``kill -9``. Returns once every line it wrote has been read."""
        self._process.kill()
        self._process.wait()
        self._reader.join(timeout=10)
        self._scratch.cleanup()

    def close(self) -> None:
        if self._process.poll() is None:
            try:
                # End of input stops the server, which then writes out its last spans.
                self._process.stdin.close()
                self._process.wait(timeout=30)
            except (OSError, subprocess.TimeoutExpired):
                self._process.kill()
                self._process.wait()
        self._reader.join(timeout=10)
        self._scratch.cleanup()


class Stack:
    def __init__(
        self, url: URL, provider: str = "normal", seed: int = 1, *,
        trace_file: Path | None = None, hold: str | None = None, **queue_options: Any,
    ) -> None:
        """``queue_options`` go to TaskQueue. ``hold`` is for the first worker only."""
        self.url, self.provider, self.seed = url, provider, seed
        self.trace_file = trace_file
        self.settings = read_queue_settings()
        self.subjects: list[str] = []
        self.holding = threading.Event()
        self._gemini_cap: int | None = None
        self.queue = TaskQueue(self.settings, seed=seed, **queue_options)
        self.api = self.worker = None
        try:
            self.queue.start()
            self.api = self._child("api")
            self._ready = self.api.read()
            self._start_worker(hold)
        except BaseException:
            self.close()
            raise

    def _child(self, role: str, **options: Any) -> Child:
        trace_file = self.trace_file
        if trace_file and role == "worker":
            trace_file = trace_file.with_name(
                trace_file.name.replace(".trace.jsonl", ".worker.trace.jsonl")
            )
        return Child(
            role, self.url, provider=self.provider, seed=self.seed,
            on_message=self._on_message, trace_file=trace_file, **options,
        )

    def _start_worker(self, hold: str | None) -> None:
        self.worker = self._child("worker", gemini_cap=self.settings.worker_concurrency, hold=hold)
        ready = self.worker.read()
        self._gemini_cap = ready["gemini_cap"]
        self.queue.worker_url = f"http://127.0.0.1:{ready['port']}"

    def restart_worker(self) -> None:
        """Kill the worker with ``kill -9`` and start another, without a hold."""
        self.worker.kill()
        self._start_worker(None)

    def _on_message(self, message: dict[str, Any]) -> bool:
        if "task" in message:
            self.queue.add(message["task"])
        elif message.get("event") == "call":
            self.subjects.append(message["subject"])
        elif message.get("event") == "holding":
            self.holding.set()
        else:
            return False
        return True

    def read(self) -> dict[str, Any]:
        return self._ready

    def ask(self, command: str) -> dict[str, Any]:
        reply = self.api.ask(command)
        self.worker.ask(command)
        if command == "reset":
            self.queue.reset()
            self.subjects.clear()
        return reply

    def after_run(self) -> dict[str, Any]:
        """Wait for the queue to empty, so a run's tasks can't run into the next one."""
        drained = self.queue.wait_idle(DRAIN_SECONDS)
        return {
            "worker_peaks": self.worker.ask("samples"),
            "calls": count_provider_calls(list(self.subjects)),
            "tasks": self.queue.counts(),
            "drained": drained,
        }

    def describe(self) -> dict[str, Any]:
        return {
            "source": SOURCE, "api_cap": self._ready["gemini_cap"], "worker_cap": self._gemini_cap,
        }

    def close(self) -> None:
        # The queue first, so it does not retry against servers that are going away.
        self.queue.close()
        for child in (self.api, self.worker):
            if child:
                child.close()
