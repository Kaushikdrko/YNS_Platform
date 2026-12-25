import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app import tracing
from app.api.attempts.router import router as attempts_router
from app.api.champion.router import router as champion_router
from app.api.company_research.router import router as company_research_router
from app.api.profile.router import router as profile_router
from app.api.reports.router import router as reports_router
from app.api.resume.router import router as resume_router
from app.api.sessions.router import router as sessions_router
from app.api.speech.router import router as speech_router
from app.config import settings
from app.database import engine
from app.log_config import configure_logging
from app.middleware.error_handler import error_response, register_error_handlers
from app.middleware.request_context import REQUEST_ID_HEADER, RequestContextMiddleware
from app.routers import (
    auth_access,
    auth_otp,
    career_profiles,
    high_school_profiles,
    job_postings,
    onboarding,
    onboarding_summary,
    resumes,
    user_skills,
    users,
)

configure_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="YNS API", version="0.1.0")

# Added first so that CORS wraps it and its 500 responses stay readable.
app.add_middleware(RequestContextMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
)

register_error_handlers(app)


@app.exception_handler(SQLAlchemyError)
async def database_exception_handler(_request: Request, exception: SQLAlchemyError):
    logger.error("database_error", exc_info=exception)
    return error_response(500, {"detail": "A database error occurred while processing the request."})


@app.get("/api/health")
def health_check():
    return {"status": "ok", "message": "YNS API is running"}


app.include_router(users.router, prefix="/api")
app.include_router(auth_otp.router, prefix="/api")
app.include_router(auth_access.router, prefix="/api")
app.include_router(onboarding.router, prefix="/api")
app.include_router(career_profiles.router, prefix="/api")
app.include_router(high_school_profiles.router, prefix="/api")
app.include_router(user_skills.router, prefix="/api")
app.include_router(resumes.router, prefix="/api")
app.include_router(job_postings.router, prefix="/api")
app.include_router(company_research_router, prefix="/api")

# The onboarding summary endpoint returns a single AI-ready context object for
# the interview generator, so AI code does not need to query individual tables.
app.include_router(onboarding_summary.router, prefix="/api")

app.include_router(sessions_router, prefix="/api/sessions", tags=["sessions"])
app.include_router(attempts_router, prefix="/api/sessions", tags=["sessions"])
app.include_router(reports_router, prefix="/api/reports", tags=["reports"])
app.include_router(resume_router, prefix="/api/resume", tags=["resume"])
app.include_router(speech_router, prefix="/api")
app.include_router(profile_router, prefix="/api/profile", tags=["profile"])

# Champion Dashboard (organization-wide student engagement). Every route
# requires an allowlisted champion email — see app/api/champion/router.py.
app.include_router(champion_router, prefix="/api/champion", tags=["champion"])

# Last, once every route is added. Does nothing unless TRACING is on.
tracing.setup(app, "yns-api", engine)
