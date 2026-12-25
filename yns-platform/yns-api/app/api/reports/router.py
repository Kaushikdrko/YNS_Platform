from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from app.api.reports import jobs, service
from app.api.reports.models import GenerateReportResponse, ReportStatusResponse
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


@router.get("/{session_id}/status", response_model=ReportStatusResponse)
def get_report_status(
    session_id: str,
    user_id: str = Depends(get_current_student),
):
    get_owned_session(session_id, user_id)
    return jobs.get_status(session_id)


@router.post(
    "/{session_id}",
    response_model=GenerateReportResponse,
    responses={202: {"model": ReportStatusResponse}},
)
def create_report(
    session_id: str,
    user_id: str = Depends(get_current_student),
):
    """The report, or 202 while the worker writes it. Safe to repeat, also after a failure."""
    report = service.request_report(get_owned_session(session_id, user_id))
    if report is None:
        pending = ReportStatusResponse(status="pending", error_code=None)
        return JSONResponse(status_code=202, content=pending.model_dump())
    return _response(report)
