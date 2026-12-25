import logging
import time
from datetime import datetime, timezone
from typing import BinaryIO

from sqlalchemy.orm import Session

from app.models import Resume
from app.services.profile_store import write_resume_extracted_text
from app.services.resume_parser import parse_resume_pdf
from app.services.resume_storage import delete_resume, read_resume, save_resume

"""Upload a resume: the file bytes through ``resume_storage``, then the
``resumes`` row (Cloud SQL).
"""

logger = logging.getLogger(__name__)

# Stated beside the file picker in yns-web/components/onboarding/FileUpload.tsx.
MAX_RESUME_BYTES = 5 * 1024 * 1024
_CHUNK_BYTES = 64 * 1024


class ResumeTooLarge(Exception):
    pass


def read_upload(file: BinaryIO) -> bytes:
    """Read a resume, stopping as soon as it is over the size limit."""
    content = bytearray()
    while chunk := file.read(_CHUNK_BYTES):
        content += chunk
        if len(content) > MAX_RESUME_BYTES:
            raise ResumeTooLarge
    return bytes(content)


def _safe_file_name(file_name: str) -> str:
    import re

    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "-", file_name.strip())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-").lower()
    return cleaned


def upload_and_store_resume(
    db: Session,
    user_id: str,
    file_name: str,
    content: bytes,
    mime_type: str | None,
) -> Resume:
    safe_name = _safe_file_name(file_name) or "resume"
    storage_path = f"{user_id}/{int(time.time() * 1000)}-{safe_name}"

    save_resume(storage_path, content, mime_type)

    try:
        resume = Resume(
            user_id=user_id,
            file_name=file_name,
            storage_path=storage_path,
            mime_type=mime_type,
            file_size=len(content),
            extracted_text=None,
            created_at=datetime.now(timezone.utc),
        )
        db.add(resume)
        db.flush()
        # Detached before the commit, so reading its fields later doesn't open
        # a new transaction that would stay open through the AI call.
        db.expunge(resume)
    except Exception:
        db.rollback()
        _discard_file(storage_path)
        raise

    try:
        db.commit()
    except Exception:
        # The row may have been saved before the connection dropped, so the file
        # stays: an unused file is better than a row that points at nothing.
        db.rollback()
        raise
    return resume


def _discard_file(storage_path: str) -> None:
    try:
        delete_resume(storage_path)
    except Exception as exc:
        logger.error("resume_cleanup_failed", exc_info=exc)


def try_parse_resume(resume: Resume) -> tuple[str, str | None]:
    """Best-effort parse; failure never blocks the upload. Returns (status, warning)."""
    file_name = resume.file_name or ""
    is_pdf = resume.mime_type == "application/pdf" or file_name.lower().endswith(".pdf")

    if not is_pdf:
        return "skipped", "Resume uploaded. Automatic resume analysis currently supports PDF files only."

    try:
        pdf_bytes = read_resume(resume.storage_path)
        facts = parse_resume_pdf(pdf_bytes)
        write_resume_extracted_text(resume.id, facts.model_dump_json())
        return "parsed", None
    except Exception as exc:
        logger.error("resume_parse_failed", exc_info=exc)
        return "failed", "Resume uploaded, but we couldn't analyze it right now."
