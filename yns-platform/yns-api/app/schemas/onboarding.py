from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

OnboardingUserType = Literal["high_school", "college", "recent_grad"]
# Mirrored in yns-web/lib/validations/onboarding.ts.
MAX_PROBLEM_LENGTH = 500


class CareerProfileDraft(BaseModel):
    major: str = ""
    target_field: str = ""
    target_level: str = ""
    skills: list[str] = Field(default_factory=list)
    has_job_posting: bool = False
    company: str = ""
    posting_url: str = ""
    job_description: str = ""


class HighSchoolProfileDraft(BaseModel):
    grade: str = ""
    target_colleges: list[str] = Field(default_factory=list)
    interested_major_or_field: str = ""
    interview_type: str = ""
    activities: str = ""
    has_specific_prompt: bool = False
    college_or_program_name: str = ""
    interview_description: str = ""


class OnboardingSubmitRequest(BaseModel):
    name: str
    user_type: OnboardingUserType
    problem_to_solve: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=MAX_PROBLEM_LENGTH)
    ] = ""
    career_profile: CareerProfileDraft | None = None
    high_school_profile: HighSchoolProfileDraft | None = None


class OnboardingSubmitResponse(BaseModel):
    success: bool
    error: str | None = None
    # Set when the profile was saved but the resume was not.
    warning: str | None = None
