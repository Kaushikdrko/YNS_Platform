"""The worker, which scores answers and writes reports.

It is the API's image, started with ``uvicorn app.worker:app``.

Nothing here checks who is calling. Cloud Run does that before our code runs: the
service is private, and only the account Cloud Tasks signs in as may invoke it. So
never make the service public, and never add these routes to the API.

Cloud Tasks reads only the status. 2xx means done, and anything else is sent again.
"""

import logging
import os
from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import tracing
from app.api.attempts import service as attempts
from app.api.reports import jobs, sweep
from app.api.reports import service as reports
from app.api.sessions import scoring
from app.config import settings
from app.database import SessionLocal, engine
from app.log_config import configure_logging
from app.middleware.error_handler import register_error_handlers
from app.middleware.request_context import RequestContextMiddleware
from app.models import InterviewTurn, ReportJob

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


class WriteReportTask(BaseModel):
    model_config = {"extra": "forbid"}

    session_id: UUID


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/tasks/score")
def score(task: ScoreTask):
    return _run(lambda: scoring.score_queued_answer(
        str(task.session_id), task.turn_index, task.answer_version,
    ))


@app.post("/tasks/score-attempt")
def score_attempt(task: ScoreAttemptTask):
    return _run(lambda: attempts.score_queued_attempt(str(task.attempt_id)))


@app.post("/tasks/write-report")
def write_report(task: WriteReportTask):
    return _run(lambda: reports.write_queued_report(str(task.session_id)))


@app.post("/tasks/sweep")
def sweep_lost_work():
    """Called by Cloud Scheduler, which only needs to see a 2xx."""
    return sweep.sweep()


def _run(run: Callable[[], str]):
    try:
        result = run()
    except Exception as exc:
        if not scoring.is_temporary(exc):
            raise
        logger.warning("scoring_postponed", exc_info=exc)
        raise HTTPException(status_code=503, detail="The work can't be done right now.") from None
    if result == "busy":
        # Retry this delivery if the active worker dies before it saves its result.
        raise HTTPException(status_code=503, detail="Another worker is already doing this.")
    if result == "changed":
        raise HTTPException(status_code=503, detail="The scores changed while the report was written.")
    return {"result": result}


def _exit_after_first_claim(
    claim: Callable[[Any], Any],
    held_since: Callable[[Any], Any],
    describe: Callable[[Any], dict[str, Any]],
):
    """``claim``, but the process dies as soon as it holds an answer or a report.

    A claim that replaces a dead worker's goes ahead, so each item is interrupted once
    and can then recover.
    """

    def claim_and_exit(item: Any) -> Any:
        is_first = held_since(item) is None
        claimed = claim(item)
        if is_first and claimed is not None:
            # Matches each exit to its recovery. The request ID changes with every delivery.
            logger.warning("worker_exit_after_claim", extra={"data": describe(item)})
            # Nothing is cleaned up or released, as when a machine is lost.
            os._exit(1)
        return claimed

    return claim_and_exit


def _answer_held_since(turn: dict[str, Any]) -> Any:
    with SessionLocal() as db:
        return db.scalar(select(InterviewTurn.scoring_claimed_at).where(InterviewTurn.id == turn["id"]))


def _describe_answer(turn: dict[str, Any]) -> dict[str, Any]:
    names = ("session_id", "turn_index", "answer_version")
    return {"work": "answer", **{name: turn[name] for name in names}}


def _report_held_since(session_id: str) -> Any:
    with SessionLocal() as db:
        return db.scalar(select(ReportJob.claimed_at).where(ReportJob.session_id == session_id))


# The recovery drill, on staging only (app/config.py). Revisions are not covered.
if settings.worker_exit_after_claim:
    scoring.claim_answer = _exit_after_first_claim(
        scoring.claim_answer, _answer_held_since, _describe_answer
    )
    jobs.claim = _exit_after_first_claim(
        jobs.claim, _report_held_since, lambda session_id: {"work": "report", "session_id": session_id}
    )


# Only Cloud Tasks can call this service, so its trace header can be trusted.
tracing.setup(app, "yns-worker", engine, trust_caller=True)
