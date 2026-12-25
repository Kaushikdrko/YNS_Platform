from typing import Literal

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
    recent_turns: list[dict],
) -> InterviewerResponse:
    prompt = build_interviewer_prompt(current_question, answer, recent_turns)

    raw = call_gemini(
        contents=prompt,
        system=INTERVIEWER_SYSTEM,
        response_model=InterviewerResponse,
        task="interviewer_reply",
        prompt_version=INTERVIEWER_PROMPT_VERSION,
    )

    return InterviewerResponse(**raw)
