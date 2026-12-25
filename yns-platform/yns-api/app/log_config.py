"""Structured logs for everything under the ``app`` logger.

One JSON object per line, each with the current request ID. Exceptions are
reduced to their types and code locations: their messages can quote student
answers, resume text or tokens.
"""

import json
import logging
import sys
import traceback
from contextvars import ContextVar
from types import TracebackType

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def describe_exception(exc: BaseException) -> dict:
    """Type and code location of an exception and its causes, with no values."""
    chain = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append({"type": type(current).__name__, "at": _locations(current.__traceback__)})
        current = current.__cause__ or (
            None if current.__suppress_context__ else current.__context__
        )
    return {"chain": chain}


def _locations(tb: TracebackType | None) -> list[str]:
    frames = traceback.extract_tb(tb)
    return [f"{frame.filename}:{frame.lineno} in {frame.name}" for frame in frames[-12:]]


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "severity": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            "request_id": request_id_var.get(),
            **getattr(record, "data", {}),
        }
        if record.exc_info and record.exc_info[1] is not None:
            entry["error"] = describe_exception(record.exc_info[1])
        return json.dumps(entry, default=str)


def configure_logging() -> None:
    logger = logging.getLogger("app")
    if any(isinstance(handler.formatter, JsonFormatter) for handler in logger.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    # Replaced by the request line in app/middleware/request_context.py, which
    # has the request ID and leaves out query strings (they hold search text).
    logging.getLogger("uvicorn.access").disabled = True
