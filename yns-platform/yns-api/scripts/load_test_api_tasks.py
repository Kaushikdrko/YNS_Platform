"""A local stand-in for the Cloud Tasks queue and the scheduler that runs the sweep.

It is not Cloud Tasks. It takes the task the app would have sent, delivers its body
and headers to the worker over HTTP, and sends it again after a non-2xx reply or a
dropped connection, with the queue settings in ``infra/``. Unlike Cloud Tasks it
keeps tasks in memory, never sends a burst above the dispatch rate, and adds no
headers of its own. It uses nothing from ``app`` or from the load test.
"""

import asyncio
import base64
import random
import re
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

import httpx

INFRA_DIR = Path(__file__).resolve().parents[2] / "infra"
SOURCE = "infra/variables.tf (queue and worker defaults) and infra/scheduler.tf (sweep)"
SWEEP_PATH = "/tasks/sweep"


@dataclass(frozen=True)
class QueueSettings:
    max_concurrent: int
    per_second: float
    max_attempts: int
    min_backoff: float
    max_backoff: float
    max_doublings: int
    # Cloud Run ends a worker request after this long.
    request_timeout: float
    sweep_seconds: float
    # One worker instance's requests at once, which is also its Gemini cap.
    worker_concurrency: int

    def backoff(self, retry: int) -> float:
        """The wait before the ``retry``-th retry, counted from 1.

        Cloud Tasks doubles the wait ``max_doublings`` times, then adds that last
        step each time, and never waits more than ``max_backoff``.
        """
        doublings = min(retry - 1, self.max_doublings)
        steps = max(1, retry - self.max_doublings)
        return min(self.max_backoff, self.min_backoff * 2**doublings * steps)


def read_queue_settings(infra: Path = INFRA_DIR) -> QueueSettings:
    """The defaults Terraform would apply. A .tfvars file is not read."""
    variables = (infra / "variables.tf").read_text()

    def default(name: str) -> int:
        block = re.search(rf'variable "{name}" \{{(.*?)\n\}}', variables, re.DOTALL)
        found = block and re.search(r"^\s*default\s*=\s*(\d+)\s*$", block[1], re.MULTILINE)
        if not found:
            raise RuntimeError(f"No default for {name} in {infra / 'variables.tf'}")
        return int(found[1])

    schedule = re.search(r'schedule\s*=\s*"\*/(\d+) \* \* \* \*"', (infra / "scheduler.tf").read_text())
    if not schedule:
        raise RuntimeError("The sweep's schedule in infra/scheduler.tf is not '*/N * * * *'.")
    return QueueSettings(
        max_concurrent=default("queue_max_concurrent_dispatches"),
        per_second=default("queue_max_dispatches_per_second"),
        max_attempts=default("queue_max_attempts"),
        min_backoff=default("queue_min_backoff_seconds"),
        max_backoff=default("queue_max_backoff_seconds"),
        max_doublings=default("queue_max_doublings"),
        request_timeout=default("worker_timeout_seconds"),
        sweep_seconds=int(schedule[1]) * 60,
        worker_concurrency=default("worker_concurrency"),
    )


class TaskQueue:
    """Delivers tasks on an event loop in a thread of its own.

    Set ``worker_url`` before adding tasks, and again if the worker restarts.
    """

    def __init__(
        self,
        settings: QueueSettings,
        *,
        duplicate_share: float = 0.0,
        drop_share: float = 0.0,
        drop_first: tuple[str, ...] = (),
        seed: int = 0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """``drop_first`` names task paths whose first task is never delivered."""
        self.settings = settings
        self.worker_url = ""
        self.duplicate_share = duplicate_share
        self.drop_share = drop_share
        self._drop_first = set(drop_first)
        self._random = random.Random(seed)
        self._transport = transport
        self._lock = threading.Lock()
        self._counts: Counter = Counter()
        self._outstanding = 0
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._tasks: set[asyncio.Task] = set()

    def start(self) -> None:
        self._thread.start()
        asyncio.run_coroutine_threadsafe(self._open(), self._loop).result(timeout=10)

    def close(self) -> None:
        if not self._thread.is_alive():
            return
        asyncio.run_coroutine_threadsafe(self._shut(), self._loop).result(timeout=10)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=10)
        self._loop.close()

    def add(self, task: dict[str, Any]) -> None:
        """Take one task, as the app sends it to Cloud Tasks. Safe from any thread."""
        request = task["httpRequest"]
        path = urlsplit(request["url"]).path
        with self._lock:
            self._counts["sent"] += 1
            if path in self._drop_first or self._random.random() < self.drop_share:
                self._drop_first.discard(path)
                self._counts["dropped"] += 1
                return
            copies = 2 if self._random.random() < self.duplicate_share else 1
            self._counts["delivered_twice"] += copies - 1
            self._outstanding += copies
        body = base64.b64decode(request["body"])
        for _ in range(copies):
            self._loop.call_soon_threadsafe(self._start, path, request["headers"], body)

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()

    def counts(self) -> dict[str, int]:
        names = ("sent", "dropped", "delivered_twice", "retried", "abandoned", "sweeps", "swept")
        with self._lock:
            return {name: self._counts[name] for name in names}

    def idle(self) -> bool:
        with self._lock:
            return self._outstanding == 0

    def wait_idle(
        self, timeout: float, *, quiet: float = 1.0, sleep: Callable[[float], None] = time.sleep
    ) -> bool:
        """Wait until no task has been outstanding for ``quiet`` seconds.

        The quiet time covers a task still on its way here from a child process.
        """
        deadline = time.monotonic() + timeout
        since = None
        while time.monotonic() < deadline:
            if not self.idle():
                since = None
            elif since is None:
                since = time.monotonic()
            elif time.monotonic() - since >= quiet:
                return True
            sleep(min(0.05, quiet))
        return False

    async def _open(self) -> None:
        self._http = httpx.AsyncClient(
            transport=self._transport, timeout=self.settings.request_timeout, trust_env=False
        )
        self._places = asyncio.Semaphore(self.settings.max_concurrent)
        self._next_dispatch = 0.0
        self._keep(self._sweep_on_schedule())

    async def _shut(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        await self._http.aclose()

    def _keep(self, work: Any) -> None:
        task = self._loop.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _start(self, path: str, headers: dict[str, str], body: bytes) -> None:
        self._keep(self._deliver(path, headers, body))

    async def _deliver(self, path: str, headers: dict[str, str], body: bytes) -> None:
        try:
            for attempt in range(1, self.settings.max_attempts + 1):
                if attempt > 1:
                    await asyncio.sleep(self.settings.backoff(attempt - 1))
                    self._count("retried")
                async with self._places:
                    await self._pace()
                    if await self._send(path, headers, body) is not None:
                        return
            self._count("abandoned")
        finally:
            with self._lock:
                self._outstanding -= 1

    async def _pace(self) -> None:
        """Keep dispatches ``1 / per_second`` apart."""
        now = self._loop.time()
        at = max(now, self._next_dispatch)
        self._next_dispatch = at + 1 / self.settings.per_second
        await asyncio.sleep(at - now)

    async def _send(self, path: str, headers: dict[str, str], body: bytes) -> httpx.Response | None:
        """The reply, or None if the task has to be sent again."""
        try:
            response = await self._http.post(self.worker_url + path, headers=headers, content=body)
        except (httpx.HTTPError, httpx.InvalidURL):
            return None
        return response if response.is_success else None

    async def _sweep_on_schedule(self) -> None:
        while True:
            await asyncio.sleep(self.settings.sweep_seconds)
            self._keep(self._sweep())

    async def _sweep(self) -> None:
        # No retries, as the scheduler is set up: the next run is soon.
        response = await self._send(SWEEP_PATH, {}, b"")
        self._count("sweeps")
        if response is not None:
            self._count("swept", response.json().get("requeued", 0))

    def _count(self, name: str, by: int = 1) -> None:
        with self._lock:
            self._counts[name] += by
