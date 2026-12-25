"""Save and read resume file bytes.

With ``RESUME_STORAGE_DIR`` set, files live in that folder, for local runs.
Otherwise they stay in the Supabase Storage bucket (see docs/migration.md).
"""

from pathlib import Path

from app.config import settings
from app.services.supabase_storage import get_supabase_storage_client

_BUCKET = "resumes"


def _local_path(storage_path: str) -> Path:
    root = Path(settings.resume_storage_dir).resolve()
    # resolve() follows "..", absolute paths and symlinks before the check.
    path = (root / storage_path).resolve()
    if root not in path.parents:
        raise ValueError("Resume path is outside the storage folder.")
    return path


def save_resume(storage_path: str, content: bytes, mime_type: str | None) -> None:
    """Store a new file. An existing file is never overwritten."""
    if not settings.resume_storage_dir:
        get_supabase_storage_client().storage.from_(_BUCKET).upload(
            storage_path,
            content,
            {
                "content-type": mime_type or "application/octet-stream",
                "cache-control": "3600",
                "upsert": "false",
            },
        )
        return

    path = _local_path(storage_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    file = path.open("xb")
    try:
        with file:
            file.write(content)
    except OSError:
        path.unlink(missing_ok=True)
        raise


def read_resume(storage_path: str) -> bytes:
    if not settings.resume_storage_dir:
        return get_supabase_storage_client().storage.from_(_BUCKET).download(storage_path)
    return _local_path(storage_path).read_bytes()


def delete_resume(storage_path: str) -> None:
    """Remove a file whose database row could not be saved."""
    if not settings.resume_storage_dir:
        get_supabase_storage_client().storage.from_(_BUCKET).remove([storage_path])
        return
    _local_path(storage_path).unlink(missing_ok=True)
