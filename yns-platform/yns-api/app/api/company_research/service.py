"""Ephemeral, optional practice research. Session creation never waits on it."""

import logging
import os
import time
from dataclasses import dataclass, field
from threading import Lock

from app.services import company_research
from app.services.company_research.models import MAX_INPUT_CHARS, NOT_ENOUGH_INFORMATION, ResearchClaim

from .models import PracticeResearch

logger = logging.getLogger(__name__)

MAX_CONCURRENT = 4
MAX_ENTRIES = 1_024
PENDING_TTL_SECONDS = 60
RESULT_TTL_SECONDS = 3_600
STUDENT_COOLDOWN_SECONDS = 300


@dataclass(frozen=True)
class Target:
    student_id: str
    posting_id: str
    company: str
    job_title: str

    @classmethod
    def from_posting(
        cls, student_id: str, posting_id: str, company: str | None, job_title: str | None
    ) -> "Target":
        return cls(student_id, posting_id, (company or "").strip(), (job_title or "").strip())

    @property
    def eligible(self) -> bool:
        return 0 < len(self.company) <= MAX_INPUT_CHARS and 0 < len(self.job_title) <= MAX_INPUT_CHARS


@dataclass
class Job:
    target: Target
    started: float
    expires: float
    brief: PracticeResearch = field(default_factory=lambda: PracticeResearch(status="pending"))


class ResearchCache:
    def __init__(self) -> None:
        self._lock = Lock()
        self._jobs: dict[Target, Job] = {}

    def _purge(self, now: float) -> None:
        for target in [key for key, job in self._jobs.items() if job.expires <= now]:
            del self._jobs[target]

    def status(self, target: Target) -> PracticeResearch:
        with self._lock:
            job = self._jobs.get(target)
            if job is not None and job.expires > time.monotonic():
                return job.brief
        return PracticeResearch(status="idle")

    def start(self, target: Target) -> tuple[PracticeResearch, Job | None]:
        with self._lock:
            now = time.monotonic()
            self._purge(now)
            existing = self._jobs.get(target)
            if existing is not None:
                return existing.brief, None
            if (
                len(self._jobs) >= MAX_ENTRIES
                or sum(job.brief.status == "pending" for job in self._jobs.values()) >= MAX_CONCURRENT
                or any(
                    job.target.student_id == target.student_id
                    and now - job.started < STUDENT_COOLDOWN_SECONDS
                    for job in self._jobs.values()
                )
            ):
                return PracticeResearch(
                    status="insufficient_evidence",
                    message="Company research is temporarily unavailable. You can still start your interview.",
                ), None

            job = Job(target=target, started=now, expires=now + PENDING_TTL_SECONDS)
            self._jobs[target] = job
            return job.brief, job

    def finish(self, job: Job, result: PracticeResearch) -> None:
        with self._lock:
            now = time.monotonic()
            if self._jobs.get(job.target) is job and job.expires > now:
                job.brief = result
                job.expires = now + RESULT_TTL_SECONDS

    def pending(self, job: Job) -> bool:
        with self._lock:
            return (
                self._jobs.get(job.target) is job
                and job.brief.status == "pending"
                and job.expires > time.monotonic()
            )


cache = ResearchCache()


def research_enabled() -> bool:
    return os.getenv("COMPANY_RESEARCH_ENABLED", "").strip().lower() == "true"


def status_for(target: Target) -> PracticeResearch:
    if not research_enabled() or not target.eligible:
        return PracticeResearch(status="disabled")
    return cache.status(target)


def start_for(target: Target) -> tuple[PracticeResearch, Job | None]:
    if not research_enabled() or not target.eligible:
        return PracticeResearch(status="disabled"), None
    return cache.start(target)


def run_research(job: Job) -> None:
    if not research_enabled() or not cache.pending(job):
        return
    try:
        result = company_research.research_company(job.target.company, job.target.job_title)
        brief = PracticeResearch(status=result.status, claims=result.claims, message=result.message)
    except Exception as error:
        logger.warning("company_research_failed", extra={"data": {"error_type": type(error).__name__}})
        brief = PracticeResearch(status="insufficient_evidence", message=NOT_ENOUGH_INFORMATION)
    cache.finish(job, brief)


def ready_claims(
    student_id: str, posting_id: str, company: str | None, job_title: str | None
) -> list[ResearchClaim]:
    brief = status_for(Target.from_posting(student_id, posting_id, company, job_title))
    return brief.claims if brief.status == "ready" else []
