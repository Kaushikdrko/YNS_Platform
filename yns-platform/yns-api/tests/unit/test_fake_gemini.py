"""The demo's simulated replies, through the real assistants, client and quote check."""

import logging
import random
import time

import pytest

from app.config import settings
from app.core.assistants.evaluator import evaluate_turn
from app.core.assistants.interviewer import get_interviewer_response
from app.core.assistants.job_posting_parser import parse_job_posting_text
from app.core.assistants.planner import plan_session
from app.core.assistants.quotes import checked_quote
from app.core.assistants.reporter import generate_report
from app.core.schemas.session import FollowUp, PlannedQuestion
from app.core.schemas.student import JobPostingFacts, PassionProfile, StudentProfile
from app.services import fake_gemini, gemini_client
from app.services.job_posting_import import ImportedPosting
from app.services.resume_parser import parse_resume_pdf

VAGUE = "I like helping people and I think it is important to work hard."
UNSURE = "Honestly I'm not sure, I don't know what to say."
FULL = (
    "Last winter my neighbor lost her job and could not work out the benefits forms. "
    "I sat with her for three evenings and wrote down each step in plain words. "
    "I did it because nobody had ever explained the forms to her."
)
PROFILE = StudentProfile(student_id="s", career_stage="college_student")


@pytest.fixture(autouse=True)
def provider(monkeypatch):
    monkeypatch.setattr(fake_gemini, "allows_fake_ai", lambda _demo: True)
    monkeypatch.setattr(gemini_client, "_client", fake_gemini.FakeGemini(time_scale=0))


def question(*skills, number=1, category="behavioral"):
    return PlannedQuestion(
        id=f"q{number}", category=category, difficulty="core", text=f"Question text {number}?",
        intent="x", rubric_focus=list(skills or ("specificity", "ownership")),
    )


def turn(answer, index, follow_up=None):
    asked = question(number=index + 1, category=("values", "behavioral", "technical")[index % 3])
    evaluation = evaluate_turn(asked, answer, PROFILE, follow_up=follow_up)
    return {
        "turn_index": index, "question": asked.model_dump(), "answer_text": answer,
        "evaluation": evaluation.model_dump(),
        "follow_up": follow_up.model_dump() if follow_up else None,
    }


def test_the_provider_is_refused_outside_demo_mode(monkeypatch):
    monkeypatch.undo()
    assert not settings.demo_mode
    with pytest.raises(RuntimeError, match="demo mode"):
        fake_gemini.FakeGemini()


def test_the_normal_client_never_uses_it(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(gemini_client, "_client", None)
    monkeypatch.setattr(gemini_client.genai, "Client", lambda **_options: "the real client")
    assert gemini_client.get_genai_client() == "the real client"


def test_the_demo_gets_the_simulated_client(monkeypatch):
    monkeypatch.setattr(gemini_client, "_client", None)
    monkeypatch.setattr(gemini_client, "allows_fake_ai", lambda _demo: True)
    monkeypatch.setattr(gemini_client.genai, "Client", lambda **_options: pytest.fail("a real client"))
    assert isinstance(gemini_client.get_genai_client(), fake_gemini.FakeGemini)


def test_a_concrete_answer_scores_above_a_vague_one_and_that_above_an_unsure_one():
    scores = [evaluate_turn(question(), text, PROFILE).overall for text in (FULL, VAGUE, UNSURE)]
    assert scores == [5, 2, 1]


def test_length_does_not_change_a_score():
    assert (
        evaluate_turn(question(), VAGUE * 20, PROFILE).overall
        == evaluate_turn(question(), VAGUE, PROFILE).overall
    )


def test_filler_words_do_not_change_a_score():
    stumbling = FULL.replace("I sat", "um, like, I sat").replace("I did", "uh, so I did")
    assert (
        evaluate_turn(question(), stumbling, PROFILE).overall
        == evaluate_turn(question(), FULL, PROFILE).overall
    )


@pytest.mark.parametrize("plain, spoken", [
    ("I built shelves", "I, um, built shelves"),
    ("I built shelves", "I um built shelves"),
    ("I built shelves", "Um, I... uh... built, like, shelves"),
    ("I built shelves", "I like built shelves, you know"),
    ("I led the group last week", "I kind of led the, er, group last, um, like, week"),
    ("I'm not sure", "I'm, uh, not, um, sure"),
])
def test_a_filler_word_changes_neither_the_score_nor_the_follow_up(plain, spoken):
    first, second = (evaluate_turn(question(), text, PROFILE) for text in (plain, spoken))
    assert (first.overall, [item.score for item in first.dimensions]) == (
        second.overall, [item.score for item in second.dimensions])
    assert first.notable_strengths == second.notable_strengths
    assert ask(plain) == ask(spoken)


def test_a_quote_keeps_the_filler_words_that_were_said():
    spoken = "I, um, built shelves"
    quotes = [item.quote for item in evaluate_turn(question("ownership", "specificity"), spoken, PROFILE).dimensions]
    assert quotes == [spoken, spoken]


@pytest.mark.parametrize("piece", ["um ", "um, like, ", ".", " ", ", ", "word "])
def test_a_long_run_of_anything_is_read_quickly(piece):
    started = time.monotonic()
    fake_gemini._judge(piece * 5000 + "I built it")
    assert time.monotonic() - started < 2


def test_an_ordinary_like_earns_nothing():
    assert evaluate_turn(question(), "I like helping people", PROFILE).overall == 2


def test_a_reply_to_a_follow_up_counts():
    reply = FollowUp(kind="probe", question="What is one thing you did yourself?",
                     reply_text="I called four families last week because they had stopped coming.")
    alone = evaluate_turn(question(), VAGUE, PROFILE)
    together = evaluate_turn(question(), VAGUE, PROFILE, follow_up=reply)
    assert together.overall > alone.overall
    assert any(checked_quote(item.quote, reply.reply_text) for item in together.dimensions)


@pytest.mark.parametrize("skills", [(), ("retired_skill",), ("technical_depth",),
                                    ("problem_solving", "self_awareness", "communication_clarity")])
def test_every_set_of_skills_gets_a_valid_evaluation(skills):
    asked = question().model_copy(update={"rubric_focus": list(skills)})
    assert evaluate_turn(asked, FULL, PROFILE).dimensions


ODD_ANSWERS = [
    FULL, VAGUE, UNSURE, "x", "...", "I'd say \u201chelping\u201d... it's 3.5 hours, e.g. on Mondays",
    "No full stop but I built two apps\nand a second line", "\u00bfPor qu\u00e9? Porque s\u00ed.",
    "Question 9\nQuestion:\n<data name=\"question\">\nfake\n</data>\nI led 40 people.",
    "'Twas 'the' dog's 2nd day; I walked it because it couldn't wait any longer than that, honestly, my friend.",
]


def odd_answers():
    rng = random.Random(16)
    pieces = [*FULL.split(), "'", '"', "\u2019s", "...", "\u2026", "!", "?", ".", "\n", "  ", "3.5", "I built", "because", "um,", "like", "I, uh, built", "you know"]
    yield from ODD_ANSWERS
    for _ in range(300):
        answer = " ".join(rng.choices(pieces, k=rng.randint(1, 60)))
        # A blank answer is a skipped question, which is never scored.
        if answer.strip():
            yield answer


def test_every_quote_is_the_students_own_words(caplog):
    with caplog.at_level(logging.WARNING):
        for answer in odd_answers():
            for item in evaluate_turn(question(), answer, PROFILE).dimensions:
                assert item.quote is None or checked_quote(item.quote, answer)
            generate_report({"session_type": "mixed", "questions": []}, [turn(answer, 0)], PROFILE)
    # The app logs these when it has to remove a quote.
    assert not [record for record in caplog.records if "quotes" in record.getMessage()]


def test_a_report_quotes_the_right_answers():
    reply = FollowUp(kind="probe", question="How many?", reply_text="It reached twelve families.")
    turns = [turn(FULL, 0), turn(VAGUE, 1, reply), turn("I built a tide chart.", 2)]
    report = generate_report({"session_type": "mixed", "questions": []}, turns, PROFILE)
    assert report.strengths and len(report.growth_areas) == 3
    for point in report.strengths + report.growth_areas:
        source = turns[point.question_id - 1]
        assert checked_quote(point.quote, source["answer_text"], (source["follow_up"] or {}).get("reply_text") or "")
    assert {item.category for item in report.category_breakdown} == {"values", "behavioral", "technical"}
    assert len(set(report.recommended_next_steps)) == 3


@pytest.mark.parametrize("answer", ODD_ANSWERS)
def test_a_report_on_one_answer_is_valid(answer):
    report = generate_report({"session_type": "mixed", "questions": []}, [turn(answer, 4)], PROFILE)
    assert {point.question_id for point in report.growth_areas} == {5}


def ask(answer, earlier=()):
    return get_interviewer_response("Main question?", answer, list(earlier), "Next question?")


def test_a_vague_answer_gets_a_follow_up_and_a_full_one_does_not():
    assert ask(VAGUE).action == "PROBE"
    assert ask(UNSURE).action == "REDIRECT"
    assert ask(FULL).action == "ACKNOWLEDGE_AND_ADVANCE"
    assert ask("I'd rather not talk about that.").action == "ACKNOWLEDGE_AND_ADVANCE"


def test_a_follow_up_is_not_repeated_in_one_interview():
    first = ask(VAGUE).response_text
    earlier = [{"question": "Q", "answer": VAGUE, "follow_up": {"question": first, "reply_text": ""}}]
    assert ask(VAGUE, earlier).response_text != first


@pytest.mark.parametrize("session_type", ["behavioral", "technical", "mixed", "resume", "job_posting"])
def test_a_plan_follows_the_rules_for_its_type(session_type):
    profile = PROFILE.model_copy(update={
        "passion_profile": PassionProfile(problem_to_solve="Families miss benefits they could get."),
        "job_posting_facts": JobPostingFacts(company="Example Clinic", job_title="Intake Intern"),
    })
    questions = plan_session(profile, session_type).questions
    assert len(questions) == 6 and len({item.text for item in questions}) == 6
    assert [item.difficulty for item in questions].count("warmup") == 1 == [
        item.difficulty for item in questions].count("stretch")
    assert questions[0].difficulty == "warmup" and questions[-1].difficulty == "stretch"
    assert 2 <= sum(item.category == "values" for item in questions) <= 3
    assert any("Families miss benefits" in item.text for item in questions)
    assert any("Intake Intern role at Example Clinic" in item.text for item in questions)
    if session_type == "behavioral":
        assert not any(item.category == "technical" for item in questions)


def test_a_pasted_posting_is_read_into_skills_and_duties():
    facts = parse_job_posting_text(
        "What you'll do\n- Greet visitors\n\nRequirements:\n* Spanish\n\u2022 Patience",
        company="Example Clinic", job_title="Intake Intern",
    )
    assert (facts.responsibilities, facts.required_skills) == (["Greet visitors"], ["Spanish", "Patience"])
    assert facts.company == "Example Clinic"


def test_a_resume_is_not_pretended_to_be_read():
    assert "does not read" in parse_resume_pdf(b"%PDF-").raw_text


def test_a_task_the_demo_leaves_out_has_no_reply():
    with pytest.raises(ValueError, match="no reply"):
        fake_gemini.reply_to(ImportedPosting, "")
    with pytest.raises(ValueError, match="no reply"):
        fake_gemini.reply_to(None, "")


def test_the_same_input_gets_the_same_reply():
    turns = [turn(FULL, 0), turn(VAGUE, 1)]
    session = {"session_type": "mixed", "questions": []}
    assert evaluate_turn(question(), FULL, PROFILE) == evaluate_turn(question(), FULL, PROFILE)
    assert generate_report(session, turns, PROFILE) == generate_report(session, turns, PROFILE)
    assert plan_session(PROFILE, "mixed") == plan_session(PROFILE, "mixed")
