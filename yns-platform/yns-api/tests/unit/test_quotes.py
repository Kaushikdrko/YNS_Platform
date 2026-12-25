import logging
from unittest.mock import patch

import pytest

from app.api.sessions.models import SessionTurnDetail
from app.core.assistants.evaluator import evaluate_turn
from app.core.assistants.quotes import checked_quote
from app.core.assistants.reporter import generate_report
from app.core.schemas.report import SessionReport
from tests.unit.test_reporter import REPORT_DICT, make_profile, make_turns
from tests.unit.test_evaluator import make_question

ANSWER = "I mapped the three streets that flood first, and the council didn\u2019t \"wait\"."


@pytest.mark.parametrize(
    "quote, expected",
    [
        ("the three streets that flood first", "the three streets that flood first"),
        ("The  Three Streets\nthat flood first", "The  Three Streets\nthat flood first"),
        ("didn't \u201cwait\u201d", "didn't \u201cwait\u201d"),
        ("I mapped the three streets...", "I mapped the three streets"),
        ("\u2026streets that flood first\u2026", "streets that flood first"),
        ('"I mapped the three streets"', "I mapped the three streets"),
        ('"I mapped the three streets..."', "I mapped the three streets"),
        ("the three streets that flood first.", "the three streets that flood first"),
        ("I mapped the three streets?!", "I mapped the three streets"),
        ('"I mapped the three streets".', "I mapped the three streets"),
        ('"I mapped the three streets."', "I mapped the three streets"),
        ("I mapped, the three streets", None),
        ("I mapped four streets.", None),
        ("I mapped ... that flood first", None),
        ("I mapped four streets", None),
        ("street", None),
        ("the council didn", None),
        ("t \"wait\"", None),
        ("...", None),
        ("", None),
        (None, None),
    ],
)
def test_a_quote_must_be_in_the_answer(quote, expected):
    assert checked_quote(quote, ANSWER) == expected


def dimension(name, quote):
    return {"name": name, "score": 3, "rationale": "r", "quote": quote}


def evaluation(*quotes):
    return {
        "dimensions": [dimension(name, quote) for name, quote in zip(("specificity", "ownership"), quotes)],
        "overall": 3,
        "notable_strengths": [],
        "notable_gaps": ["g"],
    }


def test_an_invented_evaluation_quote_is_removed_and_only_the_count_is_logged(caplog):
    with patch("app.core.assistants.evaluator.call_gemini") as call:
        call.return_value = evaluation("the three streets", "I led a team of nine")
        with caplog.at_level(logging.WARNING, logger="app"):
            result = evaluate_turn(make_question(), ANSWER, make_profile())

    assert [item.quote for item in result.dimensions] == ["the three streets", None]
    assert result.dimensions[1].rationale == "r"
    [record] = [r for r in caplog.records if r.message == "quotes_removed"]
    assert record.data == {"task": "evaluate_answer", "count": 1}
    assert "nine" not in caplog.text


def test_a_saved_evaluation_is_checked_when_read():
    turn = SessionTurnDetail(
        turn_index=0,
        question=make_question().model_dump(),
        answer_text=ANSWER,
        answer_version=1,
        evaluation_status="scored",
        evaluation=evaluation("the three streets...", "invented words"),
    )

    assert [item.quote for item in turn.evaluation.dimensions] == ["the three streets", None]


def test_a_report_quote_must_come_from_the_answer_it_names():
    points = [
        {"text": "right", "quote": "used by 200 students", "question_id": 1},
        {"text": "another answer", "quote": "Python and Airflow", "question_id": 1},
        {"text": "no such question", "quote": "used by 200 students", "question_id": 9},
    ]
    with patch("app.core.assistants.reporter.call_gemini") as call:
        call.return_value = {**REPORT_DICT, "strengths": points}
        report = generate_report({"session_type": "mixed"}, make_turns(), make_profile())

    assert [(p.text, p.quote, p.question_id) for p in report.strengths] == [
        ("right", "used by 200 students", 1),
        ("another answer", None, 1),
        ("no such question", None, None),
    ]


def test_an_old_report_with_plain_text_still_loads():
    old = {**REPORT_DICT, "strengths": [], "growth_areas": ["Name a result."]}

    report = SessionReport(**old)

    assert report.strengths == []
    assert report.growth_areas[0].model_dump() == {
        "text": "Name a result.",
        "quote": None,
        "question_id": None,
    }


@pytest.mark.parametrize("apostrophe", ["'", "\u2019", "\u2018", "`", "\u00b4"])
def test_a_word_includes_its_apostrophe(apostrophe):
    answer = f"I can{apostrophe}t lead yet."

    assert checked_quote("I can", answer) is None
    assert checked_quote("I can't lead", answer) == "I can't lead"


@pytest.mark.parametrize("quote, answer", [("6\u2032 tall", "6' tall"), ('6\u2033 tall', '6" tall')])
def test_prime_marks_are_not_quotation_marks(quote, answer):
    assert checked_quote(quote, answer) is None


def test_quotes_inside_prose_are_counted_but_left_alone(caplog):
    points = [
        {"text": 'Say "I chose the route" next time.', "quote": None, "question_id": 1},
        {"text": "You wrote \u201cused by 200 students\u201d.", "quote": None, "question_id": 1},
    ]
    notes = [{"category": "values", "score": 3, "notes": 'Invented: "a bold private claim"'}]
    with patch("app.core.assistants.reporter.call_gemini") as call:
        call.return_value = {**REPORT_DICT, "strengths": points, "category_breakdown": notes}
        with caplog.at_level(logging.WARNING, logger="app"):
            report = generate_report({"session_type": "mixed"}, make_turns(), make_profile())

    assert [p.text for p in report.strengths] == [p["text"] for p in points]
    [record] = [r for r in caplog.records if r.message == "unmatched_prose_quotes"]
    assert record.data == {"task": "write_report", "count": 2}
    assert "private claim" not in caplog.text


def test_prose_quotes_in_an_evaluation_are_counted(caplog):
    reply = evaluation(None, None)
    reply["notable_gaps"] = ['Try "I decided" instead of "the three streets".']
    with patch("app.core.assistants.evaluator.call_gemini", return_value=reply):
        with caplog.at_level(logging.WARNING, logger="app"):
            result = evaluate_turn(make_question(), ANSWER, make_profile())

    assert result.notable_gaps == reply["notable_gaps"]
    [record] = [r for r in caplog.records if r.message == "unmatched_prose_quotes"]
    assert record.data == {"task": "evaluate_answer", "count": 1}
