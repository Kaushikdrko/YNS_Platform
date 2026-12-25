from app.core.prompts.planner_prompt import (
    PLANNER_PROMPT_VERSION,
    PLANNER_SYSTEM,
    build_planner_prompt,
)
from app.core.schemas.session import NewSessionPlan, SessionPlan
from app.core.schemas.student import StudentProfile
from app.services.gemini_client import call_gemini


def _summarize_resume(student_profile: StudentProfile) -> str | None:
    facts = student_profile.resume_facts
    if facts is None:
        return None
    parts = []
    if facts.experiences:
        parts.append("Experience: " + "; ".join(facts.experiences))
    if facts.skills:
        parts.append("Skills: " + ", ".join(facts.skills))
    if facts.education:
        parts.append("Education: " + "; ".join(facts.education))
    return "\n".join(parts) if parts else facts.raw_text


def _summarize_job_posting(student_profile: StudentProfile) -> str | None:
    facts = student_profile.job_posting_facts
    if facts is None:
        return None
    parts = []
    if facts.company:
        parts.append("Company: " + facts.company)
    if facts.job_title:
        parts.append("Job title: " + facts.job_title)
    if facts.company_values:
        parts.append("Stated company values: " + ", ".join(facts.company_values))
    if facts.required_skills:
        parts.append("Required skills: " + ", ".join(facts.required_skills))
    if facts.preferred_skills:
        parts.append("Preferred skills: " + ", ".join(facts.preferred_skills))
    if facts.responsibilities:
        parts.append("Responsibilities: " + "; ".join(facts.responsibilities))
    if facts.seniority_signals:
        parts.append("Seniority signals: " + ", ".join(facts.seniority_signals))
    if facts.domain_focus:
        parts.append("Domain focus: " + facts.domain_focus)
    if facts.keywords:
        parts.append("Other keywords: " + ", ".join(facts.keywords))
    return "\n".join(parts) if parts else None


def plan_session(
    student_profile: StudentProfile,
    session_type: str,
    n_questions: int = 6,
    *,
    company_research: list[str] | None = None,
) -> SessionPlan:
    resume_summary = _summarize_resume(student_profile)
    job_posting_summary = _summarize_job_posting(student_profile)

    prompt = build_planner_prompt(
        student_profile,
        resume_summary=resume_summary,
        job_posting_summary=job_posting_summary,
        session_type=session_type,
        n_questions=n_questions,
        company_research=company_research,
    )

    raw = call_gemini(
        contents=prompt,
        system=PLANNER_SYSTEM,
        response_model=NewSessionPlan,
        task="plan_session",
        prompt_version=PLANNER_PROMPT_VERSION,
    )

    # The requested mode is application state, not a model decision. Preserve it
    # so history can distinguish job-posting sessions from general mixed ones.
    return SessionPlan(**{**raw, "session_type": session_type})
