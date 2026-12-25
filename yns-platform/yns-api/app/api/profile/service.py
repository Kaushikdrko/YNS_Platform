"""Reads and writes the student's purpose on their newest career profile."""

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import CareerProfile

_NO_PROFILE = "We couldn't find your profile. Please finish onboarding, then add your answer."


def _newest_profile(db: Session, user_id: str) -> CareerProfile | None:
    return (
        db.query(CareerProfile)
        .filter(CareerProfile.user_id == user_id)
        .order_by(CareerProfile.created_at.desc().nullslast())
        .first()
    )


def get_purpose(db: Session, user_id: str) -> str | None:
    profile = _newest_profile(db, user_id)
    return profile.problem_to_solve if profile else None


def set_purpose(db: Session, user_id: str, problem_to_solve: str | None) -> str | None:
    profile = _newest_profile(db, user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail=_NO_PROFILE)

    saved = problem_to_solve or None
    profile.problem_to_solve = saved
    profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    return saved
