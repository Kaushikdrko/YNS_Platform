"""Gives each request an ID, logs one line for it and contains crashes.

A plain ASGI middleware, so the ID is set in the context that sync endpoints are
copied from. It also answers unhandled errors itself: an exception that reaches
Starlette's outer layer is re-raised to uvicorn, which prints its message.
"""

import logging
import time
import uuid

from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import tracing
from app.log_config import request_id_var

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Always our own: a caller's header is untrusted and would end up in logs.
        request_id = uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.monotonic()
        traced = tracing.start_request()
        status: int | None = None

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                tracing.record_thread_wait(traced)
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            try:
                await self.app(scope, receive, send_with_id)
            except Exception as exc:
                logger.error("unhandled_error", exc_info=exc)
                tracing.record_error(traced, exc)
                # Once a response has started it cannot be replaced.
                if status is None:
                    response = JSONResponse(
                        status_code=500,
                        content={
                            "error": "Internal server error",
                            "detail": "Something went wrong. Please try again.",
                            "request_id": request_id,
                        },
                    )
                    await response(scope, receive, send_with_id)
        finally:
            route = scope.get("route")
            logger.info(
                "request",
                extra={
                    "data": {
                        "method": scope["method"],
                        # The route pattern, not the path, which carries IDs.
                        "route": getattr(route, "path", None),
                        "status": status,
                        "duration_ms": int((time.monotonic() - start) * 1000),
                    }
                },
            )
            tracing.finish_request(traced)
            request_id_var.reset(token)
