"""The labelled answers for follow-up questions, and the runner's arithmetic. No AI calls."""

import pytest

from app.core.assistants.interviewer import InterviewerResponse
from evals.follow_ups import run

ITEMS = run.load_answers()
VAGUE = [item for item in ITEMS if item["expected"] != "move_on"]
COMPLETE = [item for item in ITEMS if item["expected"] == "move_on"]


def interviewer(asked_after):
    """Probes the answers in ``asked_after`` and moves on from the rest."""

    def suggest(_question, answer, _recent_turns, _next_question):
        action = "PROBE" if answer in asked_after else "ACKNOWLEDGE_AND_ADVANCE"
        return InterviewerResponse(action=action, response_text="Said.")

    return suggest


def answers(items):
    return [item["answer"] for item in items]


def test_each_group_is_half_high_school_and_half_college():
    assert len({item["id"] for item in ITEMS}) == 24
    for group in (VAGUE, COMPLETE):
        assert [item["stage"] for item in group].count("high_school") == 6
        assert [item["stage"] for item in group].count("college") == 6
    assert {item["expected"] for item in VAGUE} == {"probe", "redirect"}


def test_length_does_not_give_the_label_away():
    lengths = [(len(item["answer"].split()), item in COMPLETE) for item in ITEMS]

    def right(limit):
        return sum((length >= limit) == complete for length, complete in lengths)

    best = max(max(right(limit), len(ITEMS) - right(limit)) for limit in range(200))
    # No single cut-off in length sorts more than two thirds of them.
    assert best <= 16


def test_nothing_is_spent_without_the_flag(capsys):
    assert run.main([], interviewer=lambda *_args: pytest.fail("called")) == 0
    assert "24 short Gemini calls" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("vague", "complete", "met"), [(10, 2, True), (9, 0, False), (12, 3, False)]
)
def test_the_target(capsys, vague, complete, met):
    asked_after = answers(VAGUE[:vague]) + answers(COMPLETE[:complete])

    status = run.main(["--spend"], interviewer=interviewer(asked_after))

    out = capsys.readouterr().out
    assert f"{vague} of 12" in out and f"{complete} of 12" in out
    assert (status, "Target met." in out) == (0 if met else 1, met)


def test_a_run_with_failures_is_not_judged(capsys):
    def fail(*_args):
        raise RuntimeError("SECRET")

    assert run.main(["--spend"], interviewer=fail) == 1
    out = capsys.readouterr().out
    assert "24 calls failed" in out and "Target" not in out and "SECRET" not in out
