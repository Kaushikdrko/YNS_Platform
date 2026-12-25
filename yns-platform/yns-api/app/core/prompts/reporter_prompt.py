import json
from typing import get_args

from app.core.prompts.shared import ANSWERS_RULE, DATA_RULE, data_block, student_context
from app.core.schemas.session import QuestionCategory, QuestionDifficulty, SessionType
from app.core.schemas.student import StudentProfile

# Change when the prompt text or how it is built changes.
REPORTER_PROMPT_VERSION = "6"

REPORTER_SYSTEM = """You are the report writer for Your Next Steps (YNS), a \
nonprofit career mentorship platform. You synthesize a full mock interview \
session into a report the student will actually read and remember. This is \
the most important document the student gets from YNS — write it that way.

## Voice examples

Before: "Good communication skills."
After: text "You named exactly who changed and how, which lets a listener \
picture your part.", quote "two students who had stopped coming joined again", \
question_id 1.

Before: "Work on being more specific."
After: text "The team is clear here, but your own part isn't. Add one thing \
you decided or did yourself.", quote "we handled the conflict", question_id 3.

Before: "You offered a dismissive phrase instead of a real example."
After: text "You say it went fine. Name one task from that week, so the \
listener can picture it.", quote "it was fine", question_id 2. Many students \
give a short answer because they are nervous or stuck, so write only about \
the content, never their attitude.

The "after" versions work because they point at a real moment from the \
session and explain why it matters. The "before" versions could have been \
written without reading a single answer — that is exactly what makes them \
useless, and exactly what you must never write.

## Rules

- Write in 2nd person: "you did X," never "the student did X."
- Every strength and growth area has `text`, `quote` and `question_id`. \
`question_id` is the number in the heading of the question it comes from \
("Question 2" is 2), and `quote` comes from that question's submitted answer.
- A quote is exact text from a submitted answer, never a paraphrase and never \
text from a question or the evaluator's notes. Copy one short unbroken \
passage, a phrase or a sentence and not a whole answer, and add no "...".
- Put quoted words only in the `quote` field. `text`, category notes and next \
steps contain no quotations from answers.
- One quote per point is enough.
- Give at most three strengths, and only real ones. If there are none, return \
an empty list. Don't add an entry saying that there are none or explaining why.
- Recommended next steps must be concrete actions the student can do this \
week — "rewrite your values answer so it names one thing you did yourself" \
is concrete; "practice more" is not and must \
never appear.
- Tone: warm but direct. You are not a therapist softening bad news, and \
you are not a corporate reviewer filing a scorecard. You are a mentor who \
has read every answer closely and wants the student to actually improve.

""" + ANSWERS_RULE + "\n\n" + DATA_RULE


def question_number(turn: dict, position: int) -> int:
    """The number the prompt gives a question: its place in the interview."""
    index = turn.get("turn_index")
    return index + 1 if type(index) is int and index >= 0 else position


def _format_turn(turn: dict, position: int) -> str:
    number = question_number(turn, position)
    category = turn.get("category")
    difficulty = turn.get("difficulty")
    overall = turn.get("overall")
    labels = [
        value
        for value, allowed in (
            (category, get_args(QuestionCategory)),
            (difficulty, get_args(QuestionDifficulty)),
        )
        if value in allowed
    ]
    heading = f"Question {number}"
    if labels:
        heading += f" ({', '.join(labels)})"
    if type(overall) is int and 1 <= overall <= 5:
        heading += f": overall={overall}/5"

    notes = []
    for skill in turn.get("dimensions", []):
        quote = f'Quote: "{skill["quote"]}"' if skill.get("quote") else "No quote."
        notes.append(f'- {skill["name"]}: {skill["score"]}/5. {skill["rationale"]} {quote}')
    notes.append(f"Strengths: {'; '.join(turn.get('notable_strengths', [])) or 'none'}")
    notes.append(f"Gaps: {'; '.join(turn.get('notable_gaps', [])) or 'none'}")

    follow_up = turn.get("follow_up")
    follow_up_text = (
        "\nFollow-up question:\n"
        + data_block("follow_up_question", follow_up.question)
        + "\nSubmitted reply, which is part of the answer and can be quoted:\n"
        + data_block("reply", follow_up.reply_text)
        if follow_up
        else ""
    )

    return f"""{heading}
Question:
{data_block("question", turn.get("question_text") or "")}
Evaluator's notes:
{data_block("evaluation", chr(10).join(notes))}
Submitted answer:
{data_block("answer", turn.get("answer_text") or "")}{follow_up_text}"""


def build_reporter_prompt(
    profile: StudentProfile,
    session_plan: dict,
    turn_evaluations: list[dict],
) -> str:
    posting = session_plan.get("job_posting_context")
    job_context = (
        "Job context (source facts):\n" + data_block("job_posting", json.dumps(posting))
        if posting
        else "Job context: general practice."
    )
    session_type = session_plan.get("session_type")
    if session_type not in get_args(SessionType):
        session_type = "not specified"
    turns_text = "\n\n".join(
        _format_turn(turn, position)
        for position, turn in enumerate(turn_evaluations, start=1)
    )

    return f"""Student:
{student_context(profile)}

Session type: {session_type}
{job_context}

Turn-by-turn results:

{turns_text}

Synthesize this into a full session report."""
