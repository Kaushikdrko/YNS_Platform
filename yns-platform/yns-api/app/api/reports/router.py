from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.reports import service
from app.api.reports.models import GenerateReportResponse
from app.api.sessions.service import get_owned_session
from app.core.schemas.report import SessionReport
from app.dependencies import get_current_student
from app.services.session_store import get_report_for_session

router = APIRouter()


def _response(report: dict[str, Any]) -> GenerateReportResponse:
    return GenerateReportResponse(
        report=SessionReport(**{name: report[name] for name in SessionReport.model_fields}),
        unscored_turns=report["unscored_turns"],
    )


@router.get("/{session_id}", response_model=GenerateReportResponse)
def get_report(
    session_id: str,
    user_id: str = Depends(get_current_student),
):
    get_owned_session(session_id, user_id)

    report = get_report_for_session(session_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")

    return _response(report)


@router.post("/{session_id}", response_model=GenerateReportResponse)
def create_report(
    session_id: str,
    user_id: str = Depends(get_current_student),
):
    return _response(service.create_report(get_owned_session(session_id, user_id)))
