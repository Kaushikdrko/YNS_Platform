"""``uvicorn demo.queue:app``: the stand-in for Cloud Tasks and Cloud Scheduler.

The delivery, retries and sweep are the load test's, with the limits in ``infra/``.
Tasks are kept in memory. If this stops, the sweep finds the lost work, as it would
after a real lost task.
"""

import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from scripts.load_test_api_tasks import TaskQueue, read_queue_settings


@asynccontextmanager
async def deliver(app: FastAPI):
    queue = TaskQueue(read_queue_settings())
    queue.worker_url = os.getenv("DEMO_WORKER_URL", "http://demo-worker:8080")
    queue.start()
    app.state.queue = queue
    yield
    queue.close()


app = FastAPI(title="YNS demo queue", openapi_url=None, lifespan=deliver)


@app.get("/health")
def health() -> dict[str, int]:
    return app.state.queue.counts()


@app.post("/tasks")
def add(task: dict[str, Any]) -> dict[str, str]:
    app.state.queue.add(task)
    return {"status": "queued"}
