from unittest.mock import patch

from app.core.assistants.reporter import generate_report
from app.core.schemas.report import SessionReport
from app.core.schemas.student import StudentProfile


def make_turns() -> list[dict]:
    return [
        {
            "session_id": "session-1",
            "turn_index": 0,
            "question": {
                "id": "q1",
                "category": "behavioral",
                "difficulty": "warmup",
                "text": "Tell me about a project you're proud of.",
                "intent": "warm up",
                "rubric_focus": ["specificity"],
            },
            "answer_text": "I built a scheduling app used by 200 students.",
            "evaluation": {
                "dimensions": [
                    {"name": "specificity", "score": 4, "rationale": "Named a real metric.", "quote": None}
                ],
                "overall": 4,
                "notable_strengths": ["Named the exact number of students."],
                "notable_gaps": ["Could describe the technical challenge more."],
            },
        },
        {
            "session_id": "session-1",
            "turn_index": 1,
            "question": {
                "id": "q2",
                "category": "technical",
                "difficulty": "core",
                "text": "Walk me through how you built the ETL pipeline.",
                "intent": "technical depth",
                "rubric_focus": ["technical_depth"],
            },
            "answer_text": "We used Python and Airflow to schedule the jobs.",
            "evaluation": {
                "dimensions": [
                    {"name": "technical_depth", "score": 3, "rationale": "Named tools but not design choices.", "quote": None}
                ],
                "overall": 3,
                "notable_strengths": ["Named the specific tools used."],
                "notable_gaps": ["Didn't explain design tradeoffs."],
            },
        },
        {
            "session_id": "session-1",
            "turn_index": 2,
            "question": {
                "id": "q3",
                "category": "values",
                "difficulty": "stretch",
                "text": "What problem do you want to solve?",
                "intent": "values",
                "rubric_focus": ["alignment_to_passion"],
            },
            "answer_text": "I want to make education more accessible.",
            "evaluation": {
                "dimensions": [
                    {"name": "alignment_to_passion", "score": 4, "rationale": "Connected to a personal story.", "quote": None}
                ],
                "overall": 4,
                "notable_strengths": ["Tied the goal to a specific personal experience."],
                "notable_gaps": ["Could name a concrete next step toward this goal."],
            },
        },
    ]


def make_profile(**overrides) -> StudentProfile:
    defaults = dict(
        student_id="student-1",
        career_stage="college_student",
        target_role="Software Engineer",
        target_level="internship",
        interests=["Python", "React"],
        goals=["Land a software engineering internship"],
    )
    defaults.update(overrides)
    return StudentProfile(**defaults)


REPORT_DICT = {
    "overall": 4,
    "category_breakdown": [
        {"category": "behavioral", "score": 4, "notes": "Strong specificity throughout."},
        {"category": "technical", "score": 3, "notes": "Named tools but light on design reasoning."},
        {"category": "values", "score": 4, "notes": "Clear, personal connection to the mission."},
    ],
    "strengths": [
        {"text": "You named who used your app.", "quote": "used by 200 students", "question_id": 1},
        {"text": "You tied it to a goal.", "quote": "education more accessible", "question_id": 3},
    ],
    "growth_areas": [
        {"text": "Explain a tradeoff.", "quote": "Python and Airflow", "question_id": 2},
        {"text": "Describe the challenge.", "quote": None, "question_id": 1},
    ],
    "recommended_next_steps": [
        "Rewrite the ETL answer explaining why Airflow was chosen over alternatives.",
        "Practice naming a concrete next step toward the education-access goal.",
        "Record and review the warmup answer, adding one more technical detail.",
    ],
}


@patch("app.core.assistants.reporter.call_gemini")
def test_report_returns_session_report(mock_call_gemini):
    mock_call_gemini.return_value = REPORT_DICT

    session = {"session_type": "mixed"}
    report = generate_report(session, make_turns(), make_profile())

    assert isinstance(report, SessionReport)


@patch("app.core.assistants.reporter.call_gemini")
def test_report_has_all_sections(mock_call_gemini):
    mock_call_gemini.return_value = REPORT_DICT

    session = {"session_type": "mixed"}
    report = generate_report(session, make_turns(), make_profile())

    assert 1 <= report.overall <= 5
    assert len(report.category_breakdown) >= 1
    assert len(report.strengths) >= 1
    assert len(report.growth_areas) >= 1
    assert len(report.recommended_next_steps) >= 1


@patch("app.core.assistants.reporter.call_gemini")
def test_report_overall_in_range(mock_call_gemini):
    mock_call_gemini.return_value = {**REPORT_DICT, "overall": 3}

    session = {"session_type": "mixed"}
    report = generate_report(session, make_turns(), make_profile())

    assert report.overall == 3


@patch("app.core.assistants.reporter.call_gemini")
def test_report_excludes_skipped_turns(mock_call_gemini):
    mock_call_gemini.return_value = REPORT_DICT
    turns = make_turns()
    turns.insert(
        1,
        {
            "session_id": "session-1",
            "turn_index": 9,
            "question": {
                "id": "skipped-question",
                "category": "technical",
                "difficulty": "core",
            },
            "answer_text": "",
            "evaluation": {
                "overall": 5,
                "notable_strengths": ["Invented strength"],
                "notable_gaps": ["Invented gap"],
            },
        },
    )

    generate_report({"session_type": "mixed"}, turns, make_profile())

    prompt = mock_call_gemini.call_args.kwargs["contents"]
    assert "skipped-question" not in prompt
    assert "Invented strength" not in prompt


@patch("app.core.assistants.reporter.call_gemini")
def test_report_requires_at_least_one_answer(mock_call_gemini):
    skipped_turn = {
        "question": {
            "id": "skipped-question",
            "category": "technical",
            "difficulty": "core",
        },
        "answer_text": "   ",
        "evaluation": None,
    }

    try:
        generate_report({"session_type": "technical"}, [skipped_turn], make_profile())
    except ValueError as exc:
        assert str(exc) == "Answer at least one question before generating a report."
    else:
        raise AssertionError("Expected skipped-only report generation to fail.")

    mock_call_gemini.assert_not_called()
