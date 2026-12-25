from typing import Any, Literal

from pydantic import BaseModel

from app.core.prompts.interviewer_prompt import (
    INTERVIEWER_PROMPT_VERSION,
    INTERVIEWER_SYSTEM,
    build_interviewer_prompt,
)
from app.services.gemini_client import call_gemini


class InterviewerResponse(BaseModel):
    action: Literal["ACKNOWLEDGE_AND_ADVANCE", "PROBE", "REDIRECT"]
    response_text: str


def get_interviewer_response(
    current_question: str,
    answer: str,
    recent_turns: list[dict[str, Any]],
    next_question: str | None,
) -> InterviewerResponse:
    """Suggest what to say next. ``interview_controller`` decides whether to.

    ``recent_turns`` are earlier answers, oldest first, as ``question``, ``answer``
    and ``follow_up`` (None if there was none). ``next_question`` is None after the
    last question.
    """
    prompt = build_interviewer_prompt(current_question, answer, recent_turns, next_question)

    raw = call_gemini(
        contents=prompt,
        system=INTERVIEWER_SYSTEM,
        response_model=InterviewerResponse,
        task="interviewer_reply",
        prompt_version=INTERVIEWER_PROMPT_VERSION,
        # The student is waiting, so a slow or failed call is not worth repeating.
        retry_temporary=False,
    )

    return InterviewerResponse(**raw)
