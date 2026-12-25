"""The scoring worker: the API's image, started with ``uvicorn app.worker:app``.

Nothing here checks who is calling. Cloud Run does that before our code runs: the
service is private, and only the account Cloud Tasks signs in as may invoke it. So
never make the service public, and never add these routes to the API.

Cloud Tasks reads only the status. 2xx means done, and anything else is sent again.
"""

import logging
from collections.abc import Callable
from uuid import UUID

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app import tracing
from app.api.attempts import service as attempts
from app.api.sessions import scoring
from app.database import engine
from app.log_config import configure_logging
from app.middleware.error_handler import register_error_handlers
from app.middleware.request_context import RequestContextMiddleware

configure_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="YNS scoring worker", openapi_url=None)
app.add_middleware(RequestContextMiddleware)
register_error_handlers(app)


class ScoreTask(BaseModel):
    """Which answer to score. The answer itself is read from the database."""

    session_id: UUID
    turn_index: int = Field(ge=0, le=1000)
    answer_version: int = Field(ge=1)


class ScoreAttemptTask(BaseModel):
    model_config = {"extra": "forbid"}

    attempt_id: UUID


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/tasks/score")
def score(task: ScoreTask):
    return _score(lambda: scoring.score_queued_answer(
        str(task.session_id), task.turn_index, task.answer_version,
    ))


@app.post("/tasks/score-attempt")
def score_attempt(task: ScoreAttemptTask):
    return _score(lambda: attempts.score_queued_attempt(str(task.attempt_id)))


def _score(run: Callable[[], str]):
    try:
        result = run()
    except Exception as exc:
        if not scoring.is_temporary(exc):
            raise
        logger.warning("scoring_postponed", exc_info=exc)
        raise HTTPException(status_code=503, detail="Scoring is not available right now.") from None
    if result == "busy":
        # Retry this delivery if the active worker dies before it saves a score.
        raise HTTPException(status_code=503, detail="Scoring is already in progress.")
    return {"result": result}


# Only Cloud Tasks can call this service, so its trace header can be trusted.
tracing.setup(app, "yns-worker", engine, trust_caller=True)
