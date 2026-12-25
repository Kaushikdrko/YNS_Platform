"""The fake Gemini client for the API load test.

It tells the tasks apart by the response schema and replies with what the real
parsing, validation and quote check accept.
"""

import random
import threading
import time
from types import SimpleNamespace
from typing import Any, get_args

from google.genai.errors import APIError

# Synthetic. Seeded answers are built from it, so a reply can quote it.
QUOTE = "find a quiet place to study"
ANSWER = f"I want to help new students in my town {QUOTE}. " * 12

# Seconds one attempt takes, as measured on 24 December 2026 (app/services/ai_limits.py).
TASK_SECONDS = {"scoring": (1.3, 4.1), "planning": (3.9, 4.6), "report": (2.2, 2.6)}
MODES = ("normal", "slow", "rate-limited")
# Slow enough to hurt, while the slowest attempt stays inside each task's limit.
SLOW_FACTOR = 2.5
RATE_LIMITED_SHARE = 0.3
# A refusal comes back much sooner than an answer.
REFUSAL_SECONDS = 0.2


class FakeProvider:
    """Stands in for ``gemini_client._client``, and counts the calls in flight."""

    def __init__(self, mode: str = "normal", seed: int = 0, time_scale: float = 1.0) -> None:
        """``time_scale`` shortens every wait, for tests."""
        if mode not in MODES:
            raise ValueError(f"mode must be one of {', '.join(MODES)}")
        self.models = self
        self.mode = mode
        self.time_scale = time_scale
        self._random = random.Random(seed)
        self._lock = threading.Lock()
        self._in_flight = 0
        self.most = 0

    def reset(self) -> None:
        with self._lock:
            self.most = self._in_flight

    def plan(self, task: str) -> tuple[float, bool]:
        """How long the next attempt at ``task`` takes, and whether it is refused."""
        with self._lock:
            if self.mode == "rate-limited" and self._random.random() < RATE_LIMITED_SHARE:
                return REFUSAL_SECONDS * self.time_scale, True
            seconds = self._random.uniform(*TASK_SECONDS[task])
        factor = SLOW_FACTOR if self.mode == "slow" else 1.0
        return seconds * factor * self.time_scale, False

    def generate_content(self, *, config: Any, **_kwargs: Any) -> SimpleNamespace:
        task, parsed = reply_for(config.response_schema)
        seconds, refused = self.plan(task)
        with self._lock:
            self._in_flight += 1
            self.most = max(self.most, self._in_flight)
        try:
            time.sleep(seconds)
        finally:
            with self._lock:
                self._in_flight -= 1
        if refused:
            raise APIError(429, {"error": {"message": "fake", "status": "RESOURCE_EXHAUSTED"}})
        return SimpleNamespace(parsed=parsed, usage_metadata=None)


def reply_for(schema: Any) -> tuple[str, Any]:
    """The task a response schema belongs to, and a valid reply to it."""
    # Imported here: nothing from ``app`` may load before the database is chosen.
    from app.core.schemas.evaluation import TurnEvaluation
    from app.core.schemas.report import NewSessionReport
    from app.core.schemas.session import NewSessionPlan

    if isinstance(schema, type):
        if issubclass(schema, TurnEvaluation):
            return "scoring", _evaluation(schema)
        if issubclass(schema, NewSessionReport):
            return "report", schema.model_validate(_REPORT)
        if issubclass(schema, NewSessionPlan):
            return "planning", schema.model_validate(_PLAN)
    raise ValueError("The load test has no reply for this kind of AI call.")


def _evaluation(schema: Any) -> Any:
    dimension = get_args(schema.model_fields["dimensions"].annotation)[0]
    skills = [skill.value for skill in dimension.model_fields["name"].annotation]
    # A question's own skills (2 or 3) must all be scored. Otherwise the list is
    # every skill, and one is enough.
    skills = skills if len(skills) <= 3 else skills[:1]
    return schema.model_validate({
        "dimensions": [
            {"name": skill, "score": 3, "rationale": "Names a place.", "quote": QUOTE}
            for skill in skills
        ],
        "overall": 3,
        "notable_strengths": ["Names a real need."],
        "notable_gaps": ["Add a result."],
    })


_POINT = {"text": "Names a real need.", "quote": QUOTE, "question_id": 1}
_REPORT = {
    "overall": 3,
    "category_breakdown": [{"category": "values", "score": 3, "notes": "Clear purpose."}],
    "strengths": [_POINT],
    "growth_areas": [_POINT, _POINT],
    "recommended_next_steps": ["Name one person.", "Add a result.", "Say what you did."],
}
_PLAN = {
    "session_type": "behavioral",
    "questions": [{
        "id": "q1",
        "category": "values",
        "difficulty": "core",
        "text": "What problem do you want to solve?",
        "intent": "Purpose",
        "rubric_focus": ["specificity", "alignment_to_passion"],
    }],
}
