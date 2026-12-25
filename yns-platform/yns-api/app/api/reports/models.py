from pydantic import BaseModel

from app.core.schemas.report import SessionReport


class GenerateReportResponse(BaseModel):
    report: SessionReport
    # Indexes of answers that could not be scored, so the report leaves them out.
    unscored_turns: list[int]
