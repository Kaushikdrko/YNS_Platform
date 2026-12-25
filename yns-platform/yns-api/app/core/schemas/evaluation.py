from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator


class EvaluationDimension(BaseModel):
    """One scored rubric item — always substance, never delivery.

    Never score filler words, accent, or speaking style here; that is the
    Quinncia/Big Interview approach YNS explicitly rejects (see AGENTS.md).
    """

    model_config = {"extra": "forbid"}

    name: str
    score: int = Field(ge=1, le=5)
    rationale: str
    quote: str | None = None


class TurnEvaluation(BaseModel):
    model_config = {"extra": "forbid"}

    dimensions: list[EvaluationDimension]
    overall: int = Field(ge=1, le=5)
    # Empty when the answer has no real strength.
    notable_strengths: list[str] = Field(max_length=2)
    notable_gaps: list[str] = Field(min_length=1, max_length=2)


def new_evaluation_schema(skills: list[str], score_all: bool) -> type[TurnEvaluation]:
    """The schema for one new evaluation: dimension names limited to ``skills``.

    With ``score_all``, each of them must be scored. No skill may be scored
    twice. Stored evaluations may use older names, so they load with
    ``TurnEvaluation``.
    """
    # An Enum, not a Literal: a one-value Literal becomes ``const`` in the schema.
    skill_name = Enum("SkillName", {skill: skill for skill in skills}, type=str)

    class NewEvaluationDimension(EvaluationDimension):
        model_config = ConfigDict(extra="forbid", use_enum_values=True)

        name: skill_name
        rationale: str = Field(
            description="What the answer says, then what to add. Its content only, never the student's attitude."
        )

    def each_once(evaluation):
        names = [item.name for item in evaluation.dimensions]
        if len(names) != len(set(names)) or (score_all and set(names) != set(skills)):
            raise ValueError("Score each listed skill once.")
        return evaluation

    min_skills, max_skills = (len(skills), len(skills)) if score_all else (1, 3)
    return create_model(
        "NewTurnEvaluation",
        __base__=TurnEvaluation,
        __validators__={"each_once": model_validator(mode="after")(each_once)},
        dimensions=(list[NewEvaluationDimension], Field(min_length=min_skills, max_length=max_skills)),
    )
