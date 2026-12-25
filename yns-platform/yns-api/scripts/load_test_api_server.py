"""The API under load, run by ``load_test_api.py`` in a process of its own.

This launcher is the only place sign-in is replaced and the fake provider is put
in. It adds no route. It talks to the parent in JSON lines: the parent writes
"reset", "samples" or "stop" to stdin, and replies come back on stdout.
Everything else the API prints goes to stderr. In queue mode it also runs the
worker (load_test_api_worker.py), and tasks and provider calls go to stdout too.
"""

import argparse
import asyncio
import json
import os
import resource
import sys
import threading
from typing import Any, Callable, TextIO

from tests.integration import local_db

# Nothing from ``app`` is imported up here: see main().

SAMPLE_SECONDS = 0.01
# Passed on from the parent. Nothing else is, so no credential or proxy comes along.
_INHERITED = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL")


def child_environment(
    database_url: str, *, scratch_dir: str, trace_file: str | None = None,
    queue: bool = False, gemini_cap: int | None = None,
) -> dict[str, str]:
    """The child's whole environment. Nothing in it can reach a real service."""
    nowhere = os.path.join(scratch_dir, "no-credentials.json")
    environment = {
        **{name: os.environ[name] for name in _INHERITED if name in os.environ},
        "DATABASE_URL": database_url,
        "SCORING_MODE": "direct",
        "SCORING_QUEUE": "",
        "SCORING_WORKER_URL": "",
        "SCORING_CALLER_ACCOUNT": "",
        "GCP_PROJECT_ID": "load-test-no-project",
        "GOOGLE_APPLICATION_CREDENTIALS": nowhere,
        "CLOUDSDK_CONFIG": scratch_dir,
        "SUPABASE_URL": "",
        "SUPABASE_SERVICE_ROLE_KEY": "",
        "RESUME_STORAGE_DIR": scratch_dir,
        "RESEND_API_KEY": "",
        "VOICE_BUCKET": "",
        "TAVILY_API_KEY": "",
        "COMPANY_RESEARCH_ENABLED": "false",
        "OTP_BYPASS": "false",
        "FRONTEND_URL": "http://localhost:3000",
        "TRACING": "file" if trace_file else "off",
        "TRACE_FILE": trace_file or "",
    }
    if queue:
        # Names that exist nowhere. The launcher sends the tasks to the parent instead.
        environment.update(
            SCORING_MODE="queue",
            SCORING_QUEUE="projects/load-test-no-project/locations/local/queues/scoring",
            SCORING_WORKER_URL="http://worker.invalid",
            SCORING_CALLER_ACCOUNT="load-test@example.invalid",
        )
    if gemini_cap is not None:
        environment["GEMINI_MAX_CONCURRENT"] = str(gemini_cap)
    return environment


def ignore_env_file() -> None:
    """Keep ``app.config`` from reading ``.env``, which points at staging."""
    import dotenv

    dotenv.load_dotenv = lambda *_args, **_kwargs: False


# Enough for every request at once. macOS starts a shell with only 256.
OPEN_FILES = 8192


def raise_open_files() -> int:
    """Raise this process's soft limit on open files, and return what it now is."""
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    wanted = OPEN_FILES if hard == resource.RLIM_INFINITY else min(OPEN_FILES, hard)
    if soft != resource.RLIM_INFINITY and soft < wanted:
        resource.setrlimit(resource.RLIMIT_NOFILE, (wanted, hard))
        return wanted
    return soft


def replace_sign_in(app: Any) -> None:
    """Take the bearer token as the user's ID, without asking Firebase."""
    from fastapi import Header

    from app.dependencies import get_current_claims

    # Not async, like the real one, so it takes a turn on a thread as that does.
    def load_test_claims(authorization: str = Header()) -> dict[str, str]:
        return {"sub": authorization.removeprefix("Bearer ")}

    app.dependency_overrides[get_current_claims] = load_test_claims


class Samples:
    """The most of each shared resource in use since the last reset."""

    def __init__(self, connections: Any, provider: Any) -> None:
        self.connections = connections
        self.provider = provider
        self.threads_in_use = 0
        self.threads_waiting = 0

    def reset(self) -> None:
        self.threads_in_use = 0
        self.threads_waiting = 0
        self.connections.reset()
        self.provider.reset()

    async def watch_threads(self) -> None:
        """Runs on the server's event loop, which owns the thread limiter."""
        import anyio.to_thread

        limiter = anyio.to_thread.current_default_thread_limiter()
        while True:
            now = limiter.statistics()
            self.threads_in_use = max(self.threads_in_use, int(now.borrowed_tokens))
            self.threads_waiting = max(self.threads_waiting, now.tasks_waiting)
            await asyncio.sleep(SAMPLE_SECONDS)

    def peaks(self) -> dict[str, int]:
        return {
            "threads_in_use": self.threads_in_use,
            "threads_waiting": self.threads_waiting,
            "db_connections": self.connections.most,
            "provider_calls": self.provider.most,
        }


def line_writer(replies: TextIO) -> Callable[[dict[str, Any]], None]:
    """Writes one JSON line at a time, from any thread."""
    lock = threading.Lock()

    def write(message: dict[str, Any]) -> None:
        with lock:
            print(json.dumps(message), file=replies, flush=True)

    return write


async def serve(
    server: Any, samples: Samples, pool: str, commands: TextIO,
    reply: Callable[[dict[str, Any]], None], extra: dict[str, Any],
) -> None:
    import anyio.to_thread

    serving = asyncio.create_task(server.serve())
    watching = asyncio.create_task(samples.watch_threads())
    while not server.started:
        if serving.done():
            raise SystemExit("The API did not start.")
        await asyncio.sleep(0.02)

    loop = asyncio.get_running_loop()
    lines: asyncio.Queue[str] = asyncio.Queue()

    # A thread of its own, so reading never takes one of the API's threads.
    def read() -> None:
        for line in commands:
            loop.call_soon_threadsafe(lines.put_nowait, line.strip())
        # The parent is gone.
        loop.call_soon_threadsafe(lines.put_nowait, "stop")

    threading.Thread(target=read, daemon=True).start()
    reply({
        "port": server.servers[0].sockets[0].getsockname()[1],
        "thread_limit": int(anyio.to_thread.current_default_thread_limiter().total_tokens),
        "db_pool": pool,
        **extra,
    })
    while (command := await lines.get()) != "stop":
        if command == "reset":
            samples.reset()
            reply({})
        elif command == "samples":
            reply(samples.peaks())
    watching.cancel()
    server.should_exit = True
    await serving


def main(role: str = "api") -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", default="normal")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--queue", action="store_true", help="queue mode")
    parser.add_argument("--hold", help="worker only: see load_test_api_worker.py")
    options = parser.parse_args()
    raise_open_files()

    try:
        url = local_db.checked_url(os.environ.get("DATABASE_URL") or local_db.UNREACHABLE)
    except local_db.UnsafeDatabaseURL as error:
        raise SystemExit(str(error)) from None

    # Keep stdout for the parent, and send the API's logs to stderr.
    replies = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)
    sys.stdout = sys.stderr

    ignore_env_file()
    import uvicorn

    from scripts.load_test_api_provider import FakeProvider
    from scripts.load_test_scoring import ConnectionCounter, use_database

    engine = use_database(url)
    if role == "worker":
        from app.worker import app
    else:
        from app.main import app
    from app.services import gemini_client

    # Set before the server starts, so no real client is ever made.
    provider = FakeProvider(options.provider, options.seed)
    gemini_client._client = provider
    if role == "api":
        replace_sign_in(app)
    write = line_writer(replies)
    extra: dict[str, Any] = {}
    if options.queue:
        from app.config import settings
        from scripts.load_test_api_worker import count_calls, send_tasks_to_parent

        send_tasks_to_parent(write)
        count_calls(provider, write, options.hold)
        extra["gemini_cap"] = settings.gemini_max_concurrent

    samples = Samples(ConnectionCounter(engine), provider)
    pool = engine.pool
    described = f"{pool.size()} + {pool._max_overflow} overflow, {pool.timeout():g} s wait"
    config = uvicorn.Config(
        app, host="127.0.0.1", port=0, log_level="error",
        # So the server does not close a connection the client is about to reuse.
        timeout_keep_alive=120,
    )
    # The same event loop as the uvicorn command, chosen before one is running.
    config.setup_event_loop()
    asyncio.run(serve(uvicorn.Server(config), samples, described, sys.stdin, write, extra))


if __name__ == "__main__":
    main()
