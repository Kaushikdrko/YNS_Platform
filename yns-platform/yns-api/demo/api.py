"""``uvicorn demo.api:app``: the real API, with the demo's queue and Champion.

Features that need a cloud service answer with a short message. Every other route,
and every sign-in and ownership check, is the app's own.
"""

from demo.setup import send_tasks_to_the_stand_in

send_tasks_to_the_stand_in()

from fastapi import APIRouter, Depends, HTTPException  # noqa: E402

from app import admin_emails  # noqa: E402
from app.dependencies import get_current_student  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas.auth_otp import OtpStartResponse  # noqa: E402
from demo.accounts import CHAMPION  # noqa: E402

admin_emails.ADMIN_EMAILS.append(CHAMPION.email)

turned_off = APIRouter(dependency_overrides_provider=app)


@turned_off.post("/api/sessions/{session_id}/transcriptions", dependencies=[Depends(get_current_student)])
def voice(session_id: str):
    raise HTTPException(400, "Voice is turned off in the demo. Please type your answer.")


@turned_off.post("/api/job-postings/import", dependencies=[Depends(get_current_student)])
def import_posting():
    raise HTTPException(400, "Reading a link is turned off in the demo. Paste the job description instead.")


@turned_off.post("/api/auth/otp/start", response_model=OtpStartResponse)
def sign_up():
    return OtpStartResponse(
        success=False, error="Sign-up is turned off in the demo. Use an account from the README."
    )


# First, so that they are found before the app's own routes.
app.router.routes[:0] = turned_off.routes
