"""What both demo entry points change in the app: where tasks are sent."""

import os
from typing import Any

import httpx

from app.config import settings
from app.services import scoring_queue

QUEUE_URL = os.getenv("DEMO_QUEUE_URL", "http://demo-queue:8080")


class QueueSession:
    """Stands in for the signed-in session that ``scoring_queue`` posts tasks with."""

    def post(self, _url: str, *, json: dict[str, Any], timeout: float, **_limits: Any) -> Any:
        response = httpx.post(f"{QUEUE_URL}/tasks", json=json["task"], timeout=timeout, trust_env=False)
        # ``ok`` is the name ``requests`` uses.
        response.ok = response.is_success
        return response


def require_demo() -> None:
    if not settings.demo_mode:
        raise RuntimeError("The demo package only runs with DEMO_MODE=true.")


def send_tasks_to_the_stand_in() -> None:
    require_demo()
    scoring_queue._session = QueueSession()
