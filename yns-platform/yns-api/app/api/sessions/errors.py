from typing import Any

from fastapi import HTTPException


def api_error(status_code: int, code: str, message: str, **extra: Any) -> HTTPException:
    """An error the web app can tell apart by ``code``. ``extra`` must be JSON-ready."""
    return HTTPException(
        status_code=status_code, detail={"code": code, "message": message, **extra}
    )
