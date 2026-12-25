import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from google.auth.exceptions import GoogleAuthError
from google.genai.errors import APIError
from starlette.exceptions import HTTPException

from app.log_config import request_id_var
from app.services.ai_errors import AIBusyError, AIOutputError, AITimeoutError, AIUnavailableError
from app.services.rate_limits import LimitReachedError

logger = logging.getLogger(__name__)

# How long to ask a client to wait when Gemini is busy.
BUSY_RETRY_AFTER_SECONDS = 10


def error_response(status_code: int, content: dict, headers=None) -> JSONResponse:
    """An error body that carries the request ID, so a report can be traced."""
    return JSONResponse(
        status_code=status_code,
        content={**content, "request_id": request_id_var.get()},
        headers=headers,
    )


def _retry_later(status_code: int, code: str, error: str, detail: str, seconds: int) -> JSONResponse:
    return error_response(
        status_code,
        {"error": error, "detail": detail, "code": code},
        {"Retry-After": str(seconds)},
    )


def _busy_response() -> JSONResponse:
    return _retry_later(
        503,
        "ai_busy",
        "AI service is busy",
        "The AI service is busy. Please try again shortly.",
        BUSY_RETRY_AFTER_SECONDS,
    )


def register_error_handlers(app: FastAPI) -> None:
    # Unhandled exceptions are answered in request_context.py.

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        if exc.status_code < 200 or exc.status_code in (204, 304):
            return Response(status_code=exc.status_code, headers=exc.headers)
        return error_response(exc.status_code, {"detail": exc.detail}, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        # Not the whole error: it quotes the input, which can be a student's answer.
        detail = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['type']}"
            for error in exc.errors()
        )
        return error_response(422, {"error": "Validation error", "detail": detail})

    @app.exception_handler(LimitReachedError)
    async def limit_reached_handler(_request: Request, exc: LimitReachedError):
        return _retry_later(
            429,
            "rate_limited",
            "Too many requests",
            "You've done that several times in a short while. Please try again later.",
            exc.retry_after,
        )

    @app.exception_handler(AIBusyError)
    async def ai_busy_handler(_request: Request, _exc: AIBusyError):
        return _busy_response()

    @app.exception_handler(AITimeoutError)
    async def ai_timeout_handler(_request: Request, _exc: AITimeoutError):
        return error_response(
            504,
            {
                "error": "AI request timed out",
                "detail": "The AI service took too long to answer. Please try again.",
            },
        )

    @app.exception_handler(AIOutputError)
    async def ai_output_handler(_request: Request, _exc: AIOutputError):
        return error_response(
            502,
            {
                "error": "AI response was unusable",
                "detail": "The AI service returned a response we could not read. Please try again.",
            },
        )

    @app.exception_handler(AIUnavailableError)
    async def ai_unavailable_handler(_request: Request, _exc: AIUnavailableError):
        return error_response(
            502,
            {
                "error": "Gemini request failed",
                "detail": "Could not reach Vertex AI. Please try again.",
            },
        )

    @app.exception_handler(GoogleAuthError)
    async def gemini_auth_exception_handler(_request: Request, exc: GoogleAuthError):
        logger.error("google_auth_error", exc_info=exc)
        return error_response(
            502,
            {
                "error": "Gemini authentication failed",
                "detail": (
                    "Could not authenticate to Vertex AI. Locally, run "
                    "`gcloud auth application-default login`; in deployment, check "
                    "the runtime service account has roles/aiplatform.user."
                ),
            },
        )

    @app.exception_handler(APIError)
    async def gemini_status_exception_handler(_request: Request, exc: APIError):
        if exc.code == 429:
            return _busy_response()
        return error_response(
            502,
            {
                "error": "Gemini request failed",
                "detail": f"Vertex AI returned status {exc.code}. Please try again.",
            },
        )
