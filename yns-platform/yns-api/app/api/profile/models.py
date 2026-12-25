"""Data shapes for the signed-in student's own profile."""

from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.schemas.onboarding import MAX_PROBLEM_LENGTH


class Purpose(BaseModel):
    # Required, so that an empty body can't clear the answer. Null or blank does.
    problem_to_solve: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=MAX_PROBLEM_LENGTH)] | None
    )
