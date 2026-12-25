"""The signed-in student's own profile. Mounted at ``/api/profile``."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.profile import service
from app.api.profile.models import Purpose
from app.database import get_db
from app.dependencies import get_current_student

router = APIRouter()


@router.get("/purpose", response_model=Purpose)
def get_purpose(user_id: str = Depends(get_current_student), db: Session = Depends(get_db)):
    return Purpose(problem_to_solve=service.get_purpose(db, user_id))


@router.put("/purpose", response_model=Purpose)
def set_purpose(
    body: Purpose,
    user_id: str = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return Purpose(problem_to_solve=service.set_purpose(db, user_id, body.problem_to_solve))
