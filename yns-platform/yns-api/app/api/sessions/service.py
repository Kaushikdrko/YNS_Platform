"""Creating sessions, and the lookups other session code shares."""

import logging

from fastapi import HTTPException
from google.genai.errors import APIError

from app.api.company_research.service import ready_claims
from app.api.sessions.errors import api_error
from app.api.sessions.models import CreateSessionRequest
from app.config import settings
from app.core.assistants.job_posting_parser import parse_job_posting_text
from app.core.assistants.planner import plan_session
from app.core.schemas.student import StudentProfile
from app.database import SessionLocal
from app.services import rate_limits
from app.services.ai_errors import AIBusyError
from app.services.profile_store import (
    build_student_profile,
    download_resume_bytes,
    get_latest_resume_metadata,
    get_student_profile,
    write_job_posting_parsed_facts,
    write_resume_extracted_text,
)
from app.services.resume_parser import parse_resume_pdf
from app.services.session_store import (
    get_session_by_creation_key,
    get_session_with_plan,
    reached_daily_limit,
    write_session,
)

logger = logging.getLogger(__name__)


def _storage_session_type(session_type: str) -> str:
    # The live database check constraint predates resume and job-posting modes.
    # Keep the column compatible while session_plan retains the specific mode.
    return "mixed" if session_type in {"resume", "job_posting"} else session_type


def _is_busy(exc: Exception) -> bool:
    """Our cap or the provider's rate limit. The shared handler answers both."""
    return isinstance(exc, AIBusyError) or (isinstance(exc, APIError) and exc.code == 429)


def load_profile(
    user_id: str, use_job_posting: bool = True, job_posting_id: str | None = None
) -> StudentProfile:
    raw = get_student_profile(user_id, job_posting_id) if job_posting_id else get_student_profile(user_id)
    if raw is None:
        raise HTTPException(status_code=404, detail="Profile not found — complete onboarding first")

    if job_posting_id and not raw.get("job_posting_id"):
        raise HTTPException(status_code=404, detail="Job posting not found")
    if not use_job_posting or (not job_posting_id and raw["user_type"] == "high_school"):
        raw = {**raw, "job_posting_id": None, "job_posting_parsed_facts": None}

    if (
        raw.get("job_posting_id")
        and raw.get("job_posting_description")
        and not raw.get("job_posting_parsed_facts")
    ):
        # Best-effort: an unparseable job posting shouldn't block practice.
        try:
            facts = parse_job_posting_text(
                raw["job_posting_description"],
                company=raw.get("job_posting_company"),
                job_title=raw.get("job_posting_title"),
            )
        except Exception as exc:
            if job_posting_id:
                if _is_busy(exc):
                    raise
                raise HTTPException(status_code=502, detail="Unable to analyze the job description. Please try again.") from exc
            facts = None

        if facts is not None:
            write_job_posting_parsed_facts(raw["job_posting_id"], facts.model_dump())
            raw["job_posting_parsed_facts"] = facts.model_dump()

    return build_student_profile(raw)


def _is_pdf_resume(resume: dict) -> bool:
    file_name = resume.get("file_name") or ""
    return resume.get("mime_type") == "application/pdf" or file_name.lower().endswith(".pdf")


def _ensure_resume_ready_for_session(user_id: str) -> None:
    resume = get_latest_resume_metadata(user_id)

    if resume is None:
        raise HTTPException(
            status_code=400,
            detail="Upload a PDF resume before starting resume-based questions.",
        )

    if resume.get("extracted_text"):
        return

    if not _is_pdf_resume(resume):
        raise HTTPException(
            status_code=400,
            detail="Resume-based questions require a parsed PDF resume. Please upload a PDF resume.",
        )

    # A used-up limit skips the parse, so that the interview still starts.
    with SessionLocal() as db:
        try:
            rate_limits.use(db, user_id, rate_limits.RESUME)
        except rate_limits.LimitReachedError:
            return

    try:
        resume_row, pdf_bytes = download_resume_bytes(user_id, resume["id"])
        facts = parse_resume_pdf(pdf_bytes)
        write_resume_extracted_text(resume_row["id"], facts.model_dump_json())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        if _is_busy(exc):
            raise
        raise HTTPException(
            status_code=502,
            detail="Resume parsing failed. Try uploading the resume again before starting resume-based questions.",
        ) from exc


def get_owned_session(session_id: str, user_id: str) -> dict:
    session = get_session_with_plan(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if session["user_id"] != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access this session")
    _log_session("session_request", session_id)
    return session


def _log_session(event: str, session_id: str) -> None:
    """Ties this request's AI calls to a session, for scripts/ai_baseline.py."""
    logger.info(event, extra={"data": {"session_id": session_id}})


def _daily_limit_error() -> HTTPException:
    limit = settings.daily_session_limit
    return api_error(
        429,
        "daily_limit_reached",
        f"You've reached today's limit of {limit} new interviews. Nice work practicing! "
        "You can still finish one you've started or review your feedback, and start a new "
        "one after midnight Central Time.",
    )


def _same_request(session: dict, creation_hash: str) -> dict:
    """``session``, saved earlier or just now under this key, if it asked for the same thing."""
    saved = session.get("creation_hash")
    version = creation_hash.partition(":")[0]
    if saved and saved.partition(":")[0] == version and saved != creation_hash:
        raise api_error(
            409,
            "idempotency_key_reused",
            "These interview settings changed since your last try. Please start the interview again.",
        )
    return session


def create_session(user_id: str, body: CreateSessionRequest, creation_key: str | None) -> dict:
    """Plan and save a session. A repeated creation key returns the first session,
    or a 409 if the settings are different.

    Two requests with the same key at the same moment may both pay for a plan,
    but only one session is saved.
    """
    creation_hash = body.settings_hash() if creation_key else None
    if creation_key:
        existing = get_session_by_creation_key(user_id, creation_key)
        if existing is not None:
            return _same_request(existing, creation_hash)

    # Checked before any AI call, and again when saving.
    if reached_daily_limit(user_id):
        # A request with this key may have saved since the look above.
        existing = get_session_by_creation_key(user_id, creation_key) if creation_key else None
        if existing is not None:
            return _same_request(existing, creation_hash)
        raise _daily_limit_error()

    if body.session_type == "resume":
        _ensure_resume_ready_for_session(user_id)

    profile = load_profile(user_id, body.use_job_posting, body.job_posting_id)
    posting = profile.job_posting_facts
    claims = (
        ready_claims(user_id, body.job_posting_id, posting.company, posting.job_title)
        if body.use_job_posting and body.job_posting_id and posting is not None
        else []
    )
    if claims:
        plan = plan_session(profile, body.session_type, company_research=[claim.text for claim in claims])
    else:
        plan = plan_session(profile, body.session_type)
    plan.job_posting_context = profile.job_posting_facts
    plan.use_job_posting = body.use_job_posting

    session = write_session(
        {
            "user_id": user_id,
            "session_type": _storage_session_type(body.session_type),
            "status": "in_progress",
            "session_plan": plan.model_dump(),
            "creation_key": creation_key,
            "creation_hash": creation_hash,
        }
    )
    if session is None:
        raise _daily_limit_error()
    if creation_key:
        # Another request with this key may have saved first, while this one planned.
        _same_request(session, creation_hash)
    _log_session("session_created", session["id"])
    return session
