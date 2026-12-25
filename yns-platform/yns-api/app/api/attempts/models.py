from typing import Literal

from pydantic import BaseModel

from app.core.schemas.evaluation import TurnEvaluation


class SaveAttempt(BaseModel):
    model_config = {"extra": "forbid"}

    answer_text: str


class Attempt(BaseModel):
    id: str
    turn_index: int
    answer_text: str
    evaluation_status: Literal["pending", "scored", "failed"]
    evaluation: TurnEvaluation | None
    skill_changes: dict[str, int]


class AttemptList(BaseModel):
    attempts: list[Attempt]
