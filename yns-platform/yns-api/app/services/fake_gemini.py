"""Simulated AI replies for the local demo and staging's scaling tests. No model is involved.

``gemini_client`` uses this in place of the real client, so time limits, retries,
logs, schemas and the quote check all still run. A reply depends only on the request:
the same input always gets the same reply. Simple word patterns stand in for judgment.
They look at what an answer contains, never at its length or how it is worded.
"""

import hashlib
import re
import time
from collections.abc import Iterable
from types import SimpleNamespace
from typing import Any, NamedTuple, get_args

from app.config import settings
from app.core.assistants.interviewer import InterviewerResponse
from app.core.schemas.evaluation import TurnEvaluation
from app.core.schemas.report import NewSessionReport
from app.core.schemas.session import NewSessionPlan, QuestionCategory
from app.core.schemas.student import JobPostingFacts, ResumeFacts
from app.demo_mode import allows_fake_ai

# Seconds a reply takes. The first three are what the load test uses too, as measured
# on 24 December 2026 (app/services/ai_limits.py). The others are shorter guesses.
_SECONDS = {
    "scoring": (1.3, 4.1),
    "planning": (3.9, 4.6),
    "report": (2.2, 2.6),
    "interviewer": (0.8, 1.5),
    "parsing": (0.8, 1.5),
}


class FakeGemini:
    """Stands in for ``genai.Client``, whose ``models.generate_content`` is all we use."""

    def __init__(self, time_scale: float = 1.0) -> None:
        """``time_scale`` 0 replies at once."""
        if not allows_fake_ai(settings.demo_mode):
            raise RuntimeError(
                "Simulated AI replies are only allowed in demo mode, or on staging with FAKE_GEMINI."
            )
        self.models = self
        self.time_scale = time_scale

    def generate_content(self, *, contents: list[Any], config: Any, **_kwargs: Any) -> SimpleNamespace:
        prompt = "\n".join(part for part in contents if isinstance(part, str))
        task, reply = reply_to(config.response_schema, prompt)
        low, high = _SECONDS[task]
        # From the prompt, so that the wait is repeatable too.
        share = hashlib.sha256(prompt.encode()).digest()[0] / 255
        time.sleep((low + (high - low) * share) * self.time_scale)
        parsed = config.response_schema.model_validate(reply)
        return SimpleNamespace(parsed=parsed, text=parsed.model_dump_json(), usage_metadata=None)


def reply_to(schema: Any, prompt: str) -> tuple[str, dict[str, Any]]:
    """The kind of task a response schema belongs to, and the reply to it."""
    if isinstance(schema, type):
        if issubclass(schema, TurnEvaluation):
            return "scoring", _evaluation(schema, prompt)
        if issubclass(schema, InterviewerResponse):
            return "interviewer", _interviewer_reply(prompt)
        if issubclass(schema, NewSessionReport):
            return "report", _report(prompt)
        if issubclass(schema, NewSessionPlan):
            return "planning", _plan(prompt)
        if issubclass(schema, JobPostingFacts):
            return "parsing", _job_posting(prompt)
        if issubclass(schema, ResumeFacts):
            return "parsing", {
                "raw_text": "The demo does not read resumes, so nothing is known about this one."
            }
    raise ValueError("The demo has no reply for this kind of AI call.")


# --- Reading the prompt ---

# ``data_block`` in core/prompts/shared.py makes sure supplied text can't hold these tags.
_BLOCK = re.compile(r'<data name="(\w+)">\n(.*?)\n</data>', re.DOTALL)


def _blocks(prompt: str, name: str) -> list[str]:
    return [text for found, text in _BLOCK.findall(prompt) if found == name]


# --- Judging an answer ---

class Detail(NamedTuple):
    """Something an answer can hold that helps a listener picture it."""

    found: re.Pattern
    strength: str
    gap: str
    # What the interviewer asks when it is missing.
    question: str
    next_step: str


_DETAILS = {
    "own part": Detail(
        re.compile(
            r"\bI (?:\w+ly |also |then |just )?(?:(?!need|want|lik|hop|excit|interest|tir|worri|scar)\w{2,}ed|built|made|led|ran"
            r"|wrote|asked|taught|found|began|spoke|told|kept|set|drew|sold|won|got|went|gave|brought"
            r"|held|met|saw|chose|took|sat|read|put|stood|grew)\b",
            re.IGNORECASE,
        ),
        "You say what you did yourself, so a listener can picture your part.",
        "Name one thing you decided or did yourself.",
        "What is one thing you did yourself?",
        "Rewrite one answer so that it names a decision you made yourself.",
    ),
    "moment": Detail(
        re.compile(
            r"\b(?:last|this|every|one|that) (?:day|week|month|year|summer|spring|fall|winter|semester"
            r"|morning|afternoon|night|weekend|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b"
            r"|\b(?:when|after|before|during|while) (?:I|we|my|our|the|a|an|she|he|they)\b",
            re.IGNORECASE,
        ),
        "You place this in a real moment, which makes it easy to believe.",
        "Pick one moment when this happened and say what you saw.",
        "Can you tell me about one time that happened?",
        "Write down one real moment behind an answer, with the place and who was there.",
    ),
    "number": Detail(
        re.compile(
            r"\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty"
            r"|forty|fifty|sixty|hundred|thousand|half|twice|dozen)\b",
            re.IGNORECASE,
        ),
        "You give a number, so the size of this is clear.",
        "Add one number, such as how many people it reached or how long it took.",
        "How many people did this affect?",
        "Find one number for your best example, such as people helped or hours spent.",
    ),
    "reason": Detail(
        re.compile(r"\b(?:because|so that|that's why|that is why|which is why|the reason)\b", re.IGNORECASE),
        "You explain why, so your reasons are clear and not only your actions.",
        "Say why this matters to you, in one sentence that starts with because.",
        "Why does that matter to you?",
        "Finish this sentence three ways, then keep the truest one: this matters to me because.",
    ),
}
_UNSURE = re.compile(
    r"\b(?:idk|not (?:really )?sure|(?:don't|don\u2019t|do not) (?:really )?know|no idea|can't think|can\u2019t think)\b",
    re.IGNORECASE,
)
_WOULD_RATHER_NOT = re.compile(r"\brather not\b", re.IGNORECASE)
_SCORES = (2, 3, 3, 4, 5)
_LAST_GAP = "Say what you would do differently next time, and what you would keep."
_LAST_STEP = "Practice your strongest answer once more, and end it with what you learned."
# The detail that matters most for each skill.
_SKILL_DETAIL = {
    "specificity": "number",
    "self_awareness": "reason",
    "technical_depth": "reason",
    "ownership": "own part",
    "alignment_to_passion": "reason",
    "communication_clarity": "moment",
    "problem_solving": "own part",
}


_SOUNDS = r"um+|uh+m?|erm?|hmm+|ah+|eh+"
# Also ordinary words, so an answer is read both with and without them.
_FILLER_WORDS = r"like|you know|i mean|sort of|kind of|well|okay|right"
# Pauses around a filler: spaces, commas, dashes, and dots in a row. The final + stops
# the match from backtracking, which would be very slow on a long run.
_PAUSE = r"(?:[\s,\u2026\u2014\u2013]|\.(?=\.)|(?<=\.)\.)*+"


def _fillers(words: str) -> re.Pattern:
    filler = rf"(?<![\w'\u2019])(?:{words})(?![\w'\u2019])"
    # It starts only where a pause begins, not again at every character of one.
    return re.compile(
        rf"(?<![\s,\u2026\u2014\u2013])(?<!\.\.){_PAUSE}{filler}(?:{_PAUSE}{filler})*{_PAUSE}", re.IGNORECASE
    )


_FILLERS = (_fillers(_SOUNDS), _fillers(f"{_SOUNDS}|{_FILLER_WORDS}"))


def _find(pattern: re.Pattern, text: str) -> int | None:
    """Where ``pattern`` starts in ``text``, read as if the filler words weren't there.

    Nobody may score lower for saying "um". The place is in the original text, so that
    a quote keeps the student's exact words.
    """
    for fillers in _FILLERS:
        kept: list[str] = []
        places: list[int] = []
        at = 0
        for filler in fillers.finditer(text):
            kept += [*text[at:filler.start()], " "]
            places += [*range(at, filler.start()), filler.start()]
            at = filler.end()
        kept += text[at:]
        places += range(at, len(text))
        if match := pattern.search("".join(kept)):
            return places[match.start()]
    return None


def _found(pattern: re.Pattern, texts: Iterable[str]) -> bool:
    return any(_find(pattern, text) is not None for text in texts)


class Judged(NamedTuple):
    present: list[str]
    missing: list[str]
    score: int


def _judge(*texts: str) -> Judged:
    """An answer and any reply, taken together."""
    present = [name for name, detail in _DETAILS.items() if _found(detail.found, texts)]
    missing = [name for name in _DETAILS if name not in present]
    unsure = not present and _found(_UNSURE, texts)
    return Judged(present, missing, 1 if unsure else _SCORES[len(present)])


_SENTENCE = re.compile(r"[^\s.!?].*?(?=[.!?]+(?:\s|$)|$)", re.MULTILINE)
_QUOTE_WORDS = 14


def _quote(texts: list[str], wanted: str | None = None) -> str | None:
    """A short passage copied from one text: the first that shows ``wanted``, or else the first."""
    sentences = [
        match.group() for text in texts for match in _SENTENCE.finditer(text) if re.search(r"\w", match.group())
    ]
    if not sentences:
        return None
    start = 0
    chosen = sentences[0]
    if wanted:
        for sentence in sentences:
            place = _find(_DETAILS[wanted].found, sentence)
            if place is not None:
                chosen, start = sentence, place
                break
    words = list(re.finditer(r"\S+", chosen))
    if len(words) <= _QUOTE_WORDS:
        return chosen.strip()
    # A few words of run-up, then what was found.
    at = next(index for index, word in enumerate(words) if word.end() > start)
    first = max(0, min(at - 3, len(words) - _QUOTE_WORDS))
    return chosen[words[first].start():words[first + _QUOTE_WORDS - 1].end()]


# --- One reply for each task ---

def _evaluation(schema: Any, prompt: str) -> dict[str, Any]:
    texts = [_blocks(prompt, "answer")[-1], *_blocks(prompt, "reply")]
    judged = _judge(*texts)
    dimension = get_args(schema.model_fields["dimensions"].annotation)[0]
    skills = [skill.value for skill in dimension.model_fields["name"].annotation]
    # A question's own skills (2 or 3) must all be scored. Otherwise the list is
    # every skill, and one to three are enough.
    skills = skills if len(skills) <= 3 else skills[:2]
    return {
        "dimensions": [_dimension(skill, judged, texts) for skill in skills],
        "overall": judged.score,
        "notable_strengths": [_DETAILS[name].strength for name in judged.present[:2]],
        "notable_gaps": [_DETAILS[name].gap for name in judged.missing[:2]] or [_LAST_GAP],
    }


def _dimension(skill: str, judged: Judged, texts: list[str]) -> dict[str, Any]:
    name = _SKILL_DETAIL[skill]
    detail = _DETAILS[name]
    if name in judged.present:
        next_gap = _DETAILS[judged.missing[0]].gap if judged.missing else _LAST_GAP
        return {
            "name": skill, "score": min(5, judged.score + 1),
            "rationale": f"{detail.strength} {next_gap}", "quote": _quote(texts, name),
        }
    return {
        "name": skill, "score": max(1, judged.score - 1),
        "rationale": f"A listener needs one more detail here. {detail.gap}", "quote": _quote(texts),
    }


def _interviewer_reply(prompt: str) -> dict[str, str]:
    # Earlier answers come first in the prompt, so the last one is the new one.
    answer = _blocks(prompt, "answer")[-1]
    judged = _judge(answer)
    if len(judged.present) >= 2 or _found(_WOULD_RATHER_NOT, [answer]):
        return {"action": "ACKNOWLEDGE_AND_ADVANCE", "response_text": "Okay, here's the next one."}
    if judged.score == 1:
        return {
            "action": "REDIRECT",
            "response_text": "Who is one person you've seen run into something like this?",
        }
    asked = _blocks(prompt, "question")
    questions = [_DETAILS[name].question for name in judged.missing]
    # Never the same question twice in one interview.
    new = [question for question in questions if question not in asked]
    return {"action": "PROBE", "response_text": (new or questions)[0]}


# A question's heading, with the data block that student text can't imitate.
_TURN = re.compile(
    r'^Question (\d+)(?: \(([^)\n]*)\))?(?:: overall=(\d)/5)?\nQuestion:\n(?=<data name="question">)',
    re.MULTILINE,
)


class _Turn(NamedTuple):
    number: int
    category: str | None
    score: int
    texts: list[str]
    judged: Judged


def _report_turns(prompt: str) -> list[_Turn]:
    headings = list(_TURN.finditer(prompt))
    ends = [heading.start() for heading in headings[1:]] + [len(prompt)]
    turns = []
    for heading, end in zip(headings, ends):
        section = prompt[heading.end():end]
        texts = [*_blocks(section, "answer"), *_blocks(section, "reply")]
        judged = _judge(*texts)
        labels = (heading[2] or "").split(", ")
        category = labels[0] if labels[0] in get_args(QuestionCategory) else None
        turns.append(_Turn(int(heading[1]), category, int(heading[3] or judged.score), texts, judged))
    return turns


def _report(prompt: str) -> dict[str, Any]:
    turns = _report_turns(prompt)
    best_first = sorted(turns, key=lambda turn: -turn.score)
    worst_first = sorted(turns, key=lambda turn: turn.score)

    strengths = _points(best_first, "present", "strength")[:3]
    growth = _points(worst_first, "missing", "gap")
    # Two are always needed, even from one answer with every detail.
    growth += [_point(worst_first[0], _LAST_GAP), _point(worst_first[0], "End with what you learned from it.")]
    missing = [name for turn in worst_first for name in turn.judged.missing]
    steps = [_DETAILS[name].next_step for name in dict.fromkeys(missing)]
    steps += [_LAST_STEP, "Say one answer out loud to a friend, and ask what they pictured.",
              "Write down the problem you want to solve, in one sentence."]

    categories = []
    for category in dict.fromkeys(turn.category for turn in turns if turn.category):
        scores = [turn.score for turn in turns if turn.category == category]
        present = {name for turn in turns if turn.category == category for name in turn.judged.present}
        gap = next((name for name in _DETAILS if name not in present), None)
        categories.append({
            "category": category,
            "score": _average(scores),
            "notes": _DETAILS[gap].gap if gap else "Your answers here give a listener plenty to picture.",
        })
    return {
        "overall": _average([turn.score for turn in turns]),
        "category_breakdown": categories,
        "strengths": strengths,
        "growth_areas": growth[: max(2, min(3, len(turns)))],
        "recommended_next_steps": steps[:3],
    }


def _average(scores: list[int]) -> int:
    return int(sum(scores) / len(scores) + 0.5)


def _points(turns: list[_Turn], names: str, words: str) -> list[dict[str, Any]]:
    """One point for each different detail, from the first turn in the list that has it."""
    points: dict[str, dict[str, Any]] = {}
    for turn in turns:
        # At most one from each answer at first, so that a report covers several.
        name = next((name for name in getattr(turn.judged, names) if name not in points), None)
        if name:
            wanted = name if names == "present" else None
            points[name] = _point(turn, getattr(_DETAILS[name], words), wanted)
    return list(points.values())


def _point(turn: _Turn, text: str, wanted: str | None = None) -> dict[str, Any]:
    return {"text": text, "quote": _quote(turn.texts, wanted), "question_id": turn.number}


# category, difficulty, question, intent, skills. The first opens and the last closes.
_OPENING = ("values", "warmup", "What is something you have spent time on lately that you cared about?",
            "Start from something real", ["specificity", "alignment_to_passion"])
_CLOSING = ("values", "stretch", "Five years from now, what would you like to be different because of your work?",
            "Connect purpose to action", ["alignment_to_passion", "ownership"])
_PURPOSE = ("values", "core", "What problem do you want to solve, and who has it?",
            "Name the problem and the people", ["alignment_to_passion", "specificity"])
_COMMON = [
    ("behavioral", "core", "Tell me about a time you helped someone solve a problem. What did you do yourself?",
     "Show your own part", ["ownership", "specificity"]),
    ("behavioral", "core", "Tell me about a time something you tried did not work. What did you change?",
     "Learn from a setback", ["self_awareness", "problem_solving"]),
    ("behavioral", "core", "Tell me about a disagreement in a team. How did it end?",
     "Work with others", ["self_awareness", "ownership"]),
]
_TECHNICAL = [
    ("technical", "core", "Pick something you built or studied. How does the most important part of it work?",
     "Explain a mechanism", ["technical_depth", "communication_clarity"]),
    ("technical", "core", "Think of a choice you made between two ways of doing something. Why did you pick yours?",
     "Weigh a trade-off", ["technical_depth", "problem_solving"]),
    ("technical", "core", "How would you find out why something that worked yesterday is failing today?",
     "Reason through a problem", ["problem_solving", "technical_depth"]),
]


def _plan(prompt: str) -> dict[str, Any]:
    asked = re.match(r"Design a (\d+)-question (\w+) interview", prompt)
    count, session_type = int(asked[1]), asked[2]
    purpose = next(iter(_blocks(prompt, "purpose")), "")
    posting = next(iter(_blocks(prompt, "job_posting")), "")

    middle = [_PURPOSE]
    if purpose.strip():
        words = " ".join(purpose.split()[:_QUOTE_WORDS]).rstrip(".,;:!?")
        middle = [(*_PURPOSE[:2], f"You wrote about this problem: \u201c{words}\u201d. Who is one person who has it?",
                   *_PURPOSE[3:])]
    if posting:
        title = re.search(r"^Job title: (.+)$", posting, re.MULTILINE)
        company = re.search(r"^Company: (.+)$", posting, re.MULTILINE)
        role = f"the {title[1]} role" if title else "this role"
        place = f" at {company[1]}" if company else ""
        middle.append(("behavioral", "core", f"What have you done that would help you in {role}{place}?",
                       "Connect your experience to the posting", ["specificity", "ownership"]))
    if session_type == "technical":
        middle += _TECHNICAL + _COMMON
    elif session_type in ("mixed", "job_posting"):
        middle += [_COMMON[0], _TECHNICAL[0], _COMMON[1], _TECHNICAL[1], _COMMON[2], _TECHNICAL[2]]
    elif session_type == "resume":
        middle += [
            ("behavioral", "core", "Pick one role or project from your resume. What part of it was yours?",
             "Show your own part", ["ownership", "specificity"]),
            *_COMMON, *_TECHNICAL,
        ]
    else:
        middle += _COMMON
    chosen = [_OPENING, *middle[: max(0, count - 2)], _CLOSING]
    return {
        # The caller puts the requested type back.
        "session_type": session_type if session_type in ("behavioral", "technical") else "mixed",
        "questions": [
            {"id": f"q{number}", "category": category, "difficulty": difficulty, "text": text,
             "intent": intent, "rubric_focus": skills}
            for number, (category, difficulty, text, intent, skills) in enumerate(chosen, start=1)
        ],
    }


def _job_posting(prompt: str) -> dict[str, Any]:
    """The posting's bullet points, sorted by the heading above them."""
    text = next(iter(_blocks(prompt, "job_posting")), "")
    skills: list[str] = []
    duties: list[str] = []
    target = duties
    for line in text.splitlines():
        bullet = re.match(r"\s*[-*\u2022]\s*(\S.*)", line)
        if bullet:
            target.append(bullet[1].strip()[:200])
        elif line.strip():
            wants = re.search(r"require|qualif|skill|looking for|you have", line, re.IGNORECASE)
            target = skills if wants else duties
    return {"required_skills": skills[:10], "responsibilities": duties[:10]}
