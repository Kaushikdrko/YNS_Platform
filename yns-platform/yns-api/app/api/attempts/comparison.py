"""Compare only supported skill scores with compatible provenance."""

from pydantic import ValidationError

from app.core.schemas.evaluation import TurnEvaluation
from app.models import InterviewAttempt, InterviewTurn

# A revision cannot be edited after saving.
ATTEMPT_ANSWER_VERSION = 1


def _provenance(source, answer_version: int) -> tuple[str, str] | None:
    if not isinstance(source, dict):
        return None
    version = source.get("answer_version")
    model = source.get("model")
    prompt = source.get("prompt_version")
    if type(version) is not int or version != answer_version:
        return None
    if not (isinstance(model, str) and model.strip() and isinstance(prompt, str) and prompt.strip()):
        return None
    return model, prompt


def skill_changes(
    original: InterviewTurn,
    attempt: InterviewAttempt,
    evaluation: TurnEvaluation | None,
    variation: float | None,
) -> dict[str, int]:
    if variation is None or evaluation is None or original.evaluation_status != "scored":
        return {}
    # A reply makes the original score an exchange score, even if its metadata
    # is missing or claims it used the standalone prompt.
    if any((follow_up.reply_text or "").strip() for follow_up in original.follow_ups):
        return {}
    provenance = _provenance(original.evaluation_source, original.answer_version)
    if (
        provenance is None
        or provenance[1].endswith("-follow-up")
        or provenance != _provenance(attempt.evaluation_source, ATTEMPT_ANSWER_VERSION)
    ):
        return {}

    try:
        before = TurnEvaluation.model_validate(original.evaluation).dimensions
    except ValidationError:
        return {}
    original_scores = {dimension.name: dimension.score for dimension in before}
    revision_scores = {dimension.name: dimension.score for dimension in evaluation.dimensions}
    if len(original_scores) != len(before) or len(revision_scores) != len(evaluation.dimensions):
        return {}
    differences = {
        name: score - original_scores[name]
        for name, score in revision_scores.items()
        if name in original_scores
    }
    return {name: change for name, change in differences.items() if change and abs(change) >= variation}
