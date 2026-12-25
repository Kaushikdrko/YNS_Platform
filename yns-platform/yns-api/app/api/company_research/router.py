from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_student
from app.models import JobPosting

from .models import PracticeResearch, ResearchAvailability
from .service import Target, research_enabled, run_research, start_for, status_for

router = APIRouter(prefix="/job-postings", tags=["company research"])


@router.get("/research-availability", response_model=ResearchAvailability)
def get_availability(response: Response, _user_id: str = Depends(get_current_student)) -> ResearchAvailability:
    response.headers["Cache-Control"] = "no-store"
    return ResearchAvailability(enabled=research_enabled())


def owned_target(
    posting_id: UUID,
    user_id: str = Depends(get_current_student),
    db: Session = Depends(get_db),
) -> Target:
    row = (
        db.query(JobPosting.company, JobPosting.job_title)
        .filter(JobPosting.id == str(posting_id), JobPosting.user_id == user_id)
        .one_or_none()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")
    target = Target.from_posting(user_id, str(posting_id), row.company, row.job_title)
    db.rollback()
    return target


@router.get("/{posting_id}/research", response_model=PracticeResearch)
def get_research(response: Response, target: Target = Depends(owned_target)) -> PracticeResearch:
    response.headers["Cache-Control"] = "no-store"
    return status_for(target)


@router.post("/{posting_id}/research", response_model=PracticeResearch)
def start_research(background: BackgroundTasks, target: Target = Depends(owned_target)) -> PracticeResearch:
    brief, job = start_for(target)
    if job is not None:
        background.add_task(run_research, job)
    return brief
