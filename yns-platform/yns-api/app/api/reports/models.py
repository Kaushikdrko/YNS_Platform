from typing import Literal

from pydantic import BaseModel

from app.core.schemas.report import SessionReport


class GenerateReportResponse(BaseModel):
    report: SessionReport
    # Indexes of answers that could not be scored, so the report leaves them out.
    unscored_turns: list[int]


class ReportStatusResponse(BaseModel):
    # A saved report is always "ready", and "none" means that nobody has asked for one.
    status: Literal["none", "pending", "ready", "failed"]
    # Set only when "failed": scoring_failed, report_failed or gave_up.
    error_code: str | None
