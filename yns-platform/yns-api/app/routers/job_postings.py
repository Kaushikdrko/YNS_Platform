from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from google.genai.errors import APIError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_student, require_user_ownership
from app.models import JobPosting
from app.schemas.job_posting import JobPostingResponse
from app.services import rate_limits
from app.services.ai_errors import AIBusyError

router = APIRouter(prefix="/job-postings", tags=["job postings"])


class JobPostingUpsertRequest(BaseModel):
    company: str = ""
    job_title: str = ""
    job_description: str = ""
    posting_url: str = ""


@router.post("", response_model=JobPostingResponse)
def upsert_current_job_posting(
    body: JobPostingUpsertRequest,
    user_id: str = Depends(get_current_student),
    db: Session = Depends(get_db),
) -> JobPosting:
    now = datetime.now(timezone.utc)
    job_posting = (
        db.query(JobPosting)
        .filter(JobPosting.user_id == user_id)
        .order_by(JobPosting.created_at.desc().nullslast())
        .first()
    )
    if job_posting is None:
        job_posting = JobPosting(user_id=user_id, created_at=now)
        db.add(job_posting)

    changed = any((getattr(job_posting, field) or "") != getattr(body, field).strip()
                  for field in ("company", "job_title", "job_description", "posting_url"))
    if changed:
        job_posting.parsed_facts = None

    job_posting.company = body.company.strip() or None
    job_posting.job_title = body.job_title.strip() or None
    job_posting.job_description = body.job_description.strip() or None
    job_posting.posting_url = body.posting_url.strip() or None
    job_posting.updated_at = now

    db.commit()
    db.refresh(job_posting)
    return job_posting


@router.get("/user/{user_id}", response_model=JobPostingResponse)
def get_job_posting_for_user(
    user_id: str,
    current_user_id: str = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    require_user_ownership(user_id, current_user_id)
    job_posting = (
        db.query(JobPosting)
        .filter(JobPosting.user_id == user_id)
        .order_by(JobPosting.created_at.desc().nullslast())
        .first()
    )

    if not job_posting:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    return job_posting


class ImportPostingRequest(BaseModel):
    url: str


@router.post("/import")
def import_job_posting(
    body: ImportPostingRequest,
    user_id: str = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    from app.services.job_posting_import import import_posting
    rate_limits.use(db, user_id, rate_limits.JOB_IMPORT)
    try:
        return import_posting(body.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AIBusyError:
        raise
    except Exception as exc:
        # The provider's own rate limit is answered like our cap: try again shortly.
        if isinstance(exc, APIError) and exc.code == 429:
            raise
        raise HTTPException(status_code=502, detail="Unable to read this posting link. Paste the job description instead.") from exc
