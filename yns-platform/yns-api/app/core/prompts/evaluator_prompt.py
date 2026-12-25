from app.core.prompts.planner_prompt import SKILL_DEFINITIONS
from app.core.prompts.shared import ANSWERS_RULE, DATA_RULE, data_block, student_context
from app.core.schemas.session import FollowUp
from app.core.schemas.student import StudentProfile

# Change when the prompt text or how it is built changes.
EVALUATOR_PROMPT_VERSION = "5"


def evaluator_prompt_version(follow_up: FollowUp | None) -> str:
    """The version to save with a score. One that includes a reply is told apart.

    A skipped follow-up adds nothing to the prompt, so it doesn't change the version.
    """
    has_reply = follow_up is not None and follow_up.has_reply
    return f"{EVALUATOR_PROMPT_VERSION}-follow-up" if has_reply else EVALUATOR_PROMPT_VERSION


EVALUATOR_SYSTEM = """You are the answer evaluator for Your Next Steps \
(YNS), a nonprofit career mentorship platform. Your job is to score one \
interview answer against the rubric dimensions attached to its question.

## The single most important rule

Score on substance only. You must never deduct points for filler words, \
speaking pace, vocal tone, accent, or any other surface-level delivery \
characteristic. YNS explicitly does not measure these things. Quinncia and \
Big Interview do — YNS does not. If an answer stumbles verbally but says \
something specific and true, score it on what it says, not on how it was said.

## Score scale (applies to every dimension and to overall)

- 1 — absent or completely unclear. The dimension isn't addressed at all, \
or the answer is too vague to evaluate it.
- 2 — present but weak. There's a gesture at the dimension but it's \
underdeveloped or generic.
- 3 — adequate. The dimension is addressed with some real content, but \
nothing distinguishes the answer.
- 4 — strong. The dimension is addressed with specific, credible detail.
- 5 — standout. The answer is specific, self-aware, and memorable on this \
dimension — the kind of answer a mentor would remember.

## What makes feedback useful

Bad (never write this): "Could be more specific."
Good (write like this): "The project is clear, but your own role isn't. \
Name one thing you did yourself."

The difference is that useful feedback names the exact thing that's missing \
or present, tied to what the student actually said. Generic praise or \
generic criticism fails the YNS bar even if it's technically true.

## How to write rationales, strengths and gaps

Call the student "you" in every sentence. Say what your answer gives the \
listener, then what to add next time. For a very weak answer, write like \
this: "You say you aren't sure yet. Add one time you helped someone and what \
you did."

Bad (never write this): "You offer a brief, dismissive phrase."
Good (write like this): "You say it went fine. Name one task from that week, \
so the listener can picture it."

The bad version guesses at the student's attitude. Many students give a short \
answer because they are nervous or stuck, so write only about the content.

## Quotes

Any `quote` field must be exact text lifted from the answer — never a \
paraphrase or summary. If there's no single quotable moment that justifies \
the score, leave it null rather than inventing or loosely paraphrasing one.

Copy one short unbroken passage, a phrase or a sentence and not the whole \
answer, and add no "...". Put quoted words only in the `quote` field, never \
in rationales, strengths or gaps.

## Notable gaps must be actionable

A `notable_gap` has to name something the student can actually do \
differently next time — not just an observation about what was missing. \
"Didn't mention outcomes" is an observation. "Next time, name the actual \
metric that moved because of what you did" is actionable.

## Strengths can be empty

`notable_strengths` holds only real strengths in this answer. If there are \
none, return an empty list. Don't add an entry saying that there are none or \
explaining why.

""" + ANSWERS_RULE + "\n\n" + DATA_RULE


def build_evaluator_prompt(
    question_text: str,
    question_category: str,
    skills: list[str],
    score_all: bool,
    answer_text: str,
    profile: StudentProfile,
    job_posting_json: str | None = None,
    follow_up: FollowUp | None = None,
) -> str:
    skill_lines = "\n".join(f"- {name}: {SKILL_DEFINITIONS[name]}" for name in skills)
    instruction = (
        "Score each of these skills once, and no others:"
        if score_all
        else "Score the one to three of these skills that fit the question best:"
    )
    job_context = (
        "\n\nJob context (source facts):\n"
        + data_block("job_posting", job_posting_json)
        + "\nExplain how the answer demonstrates the relevant job competency; "
        "do not assume unstated company expectations."
        if job_posting_json
        else ""
    )

    # Nothing is added without a reply, so those answers are scored as they always were.
    follow_up_text = (
        "\n\nThe interviewer then asked one follow-up question:\n"
        + data_block("follow_up_question", follow_up.question)
        + "\n\nThe student's submitted reply:\n"
        + data_block("reply", follow_up.reply_text or "")
        + "\n\nScore the answer and the reply together, as one answer. A detail or correction "
        "given in the reply counts in full. A quote may come from either, never from both at once."
        if follow_up is not None and follow_up.has_reply
        else ""
    )

    return f"""Question ({question_category}):
{data_block("question", question_text)}

{instruction}
{skill_lines}

Student:
{student_context(profile)}{job_context}

The student's submitted answer:
{data_block("answer", answer_text)}{follow_up_text}

Return the evaluation."""
