from typing import get_args

from app.core.assistants.quotes import (
    check_evaluation_quotes,
    log_removed_quotes,
    log_unmatched_prose_quotes,
)
from app.core.prompts.evaluator_prompt import (
    EVALUATOR_SYSTEM,
    build_evaluator_prompt,
    evaluator_prompt_version,
)
from app.core.schemas.evaluation import TurnEvaluation, new_evaluation_schema
from app.core.schemas.session import FollowUp, PlannedQuestion, Skill
from app.core.schemas.student import StudentProfile
from app.services.gemini_client import call_gemini


def evaluate_turn(
    question: PlannedQuestion,
    answer_text: str,
    student_profile: StudentProfile,
    *,
    follow_up: FollowUp | None = None,
    retry_temporary: bool = True,
) -> TurnEvaluation:
    # A question planned before the fixed list may name none of the skills.
    attached = [name for name in dict.fromkeys(question.rubric_focus) if name in get_args(Skill)]
    skills = attached or list(get_args(Skill))
    posting = student_profile.job_posting_facts

    prompt = build_evaluator_prompt(
        question_text=question.text,
        question_category=question.category,
        skills=skills,
        score_all=bool(attached),
        answer_text=answer_text,
        profile=student_profile,
        job_posting_json=posting.model_dump_json() if posting else None,
        follow_up=follow_up,
    )

    raw = call_gemini(
        contents=prompt,
        system=EVALUATOR_SYSTEM,
        response_model=new_evaluation_schema(skills, score_all=bool(attached)),
        task="evaluate_answer",
        prompt_version=evaluator_prompt_version(follow_up),
        retry_temporary=retry_temporary,
    )

    reply = (follow_up.reply_text or "") if follow_up else ""
    evaluation, removed = check_evaluation_quotes(TurnEvaluation(**raw), answer_text, reply)
    log_removed_quotes("evaluate_answer", removed)
    prose = [
        *(dimension.rationale for dimension in evaluation.dimensions),
        *evaluation.notable_strengths,
        *evaluation.notable_gaps,
    ]
    log_unmatched_prose_quotes("evaluate_answer", prose, [answer_text, reply])
    return evaluation
