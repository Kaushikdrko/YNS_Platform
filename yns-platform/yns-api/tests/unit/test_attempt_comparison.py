import pytest

from app.api.attempts.comparison import skill_changes
from app.core.schemas.evaluation import TurnEvaluation
from app.models import InterviewAttempt, InterviewFollowUp, InterviewTurn


def evaluation(scores):
    return TurnEvaluation(
        overall=3, notable_strengths=[], notable_gaps=["One concrete next step."],
        dimensions=[{"name": name, "score": score, "rationale": "Feedback."} for name, score in scores.items()],
    )


@pytest.fixture
def comparison():
    origin = InterviewTurn(
        answer_version=2, evaluation_status="scored", follow_ups=[],
        evaluation=evaluation({
            "specificity": 2, "ownership": 4, "self_awareness": 3, "communication_clarity": 3,
        }).model_dump(),
        evaluation_source={"answer_version": 2, "model": "test-model", "prompt_version": "5"},
    )
    attempt = InterviewAttempt(
        evaluation_status="scored",
        evaluation_source={"answer_version": 1, "model": "test-model", "prompt_version": "5"},
    )
    revised = evaluation({"specificity": 3, "ownership": 2, "self_awareness": 3, "problem_solving": 5})
    return origin, attempt, revised


@pytest.mark.parametrize(("threshold", "expected"), [
    (None, {}),
    (0, {"specificity": 1, "ownership": -2}),
    (1, {"specificity": 1, "ownership": -2}),
    (1.01, {"ownership": -2}),
    (2, {"ownership": -2}),
    (2.01, {}),
])
def test_only_matching_skills_at_or_above_the_threshold_show_deltas(comparison, threshold, expected):
    assert skill_changes(*comparison, threshold) == expected


@pytest.mark.parametrize(("side", "source"), [
    ("original", None),
    ("attempt", None),
    ("original", {"answer_version": 1, "model": "test-model", "prompt_version": "5"}),
    ("attempt", {"answer_version": 2, "model": "test-model", "prompt_version": "5"}),
    ("attempt", {"answer_version": True, "model": "test-model", "prompt_version": "5"}),
    ("attempt", {"answer_version": 1, "model": "old-model", "prompt_version": "5"}),
    ("attempt", {"answer_version": 1, "model": "test-model", "prompt_version": "4"}),
    ("attempt", {"answer_version": 1, "model": "test-model"}),
])
def test_unmatched_or_unknown_provenance_withholds_deltas(comparison, side, source):
    original, attempt, revised = comparison
    target = original if side == "original" else attempt
    target.evaluation_source = source
    assert skill_changes(original, attempt, revised, 1) == {}


@pytest.mark.parametrize("reply_text", [None, "", "I directed people to the second door."])
def test_only_an_original_follow_up_with_a_reply_changes_comparability(comparison, reply_text):
    original, attempt, revised = comparison
    original.follow_ups.append(InterviewFollowUp(reply_text=reply_text))
    assert skill_changes(original, attempt, revised, 1) == (
        {} if reply_text else {"specificity": 1, "ownership": -2}
    )


def test_prompt_variant_is_incomparable_even_if_both_rows_claim_it(comparison):
    original, attempt, revised = comparison
    original.evaluation_source["prompt_version"] = "5-follow-up"
    attempt.evaluation_source["prompt_version"] = "5-follow-up"
    assert skill_changes(original, attempt, revised, 1) == {}
