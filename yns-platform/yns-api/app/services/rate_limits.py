"""How often each student may start the slow AI work that has no other limit.

Counts are in Postgres because API instances don't share memory. There is one row
for each student and action, which starts again when a new window does, so old
windows never pile up and nothing has to clean them away.

Windows are fixed, on the clock: twice the limit can get through around the change
from one window to the next.
"""

import math
import time
from datetime import datetime, timezone

from sqlalchemy import DateTime, bindparam, text
from sqlalchemy.orm import Session

from app.config import settings

JOB_IMPORT = "job_import"
# Uploading and parsing a resume count together.
RESUME = "resume"
WINDOW_SECONDS = 3600

# One statement, so that two requests at the same moment can't both read the old
# count. A request from an instance whose clock is behind counts in the newer window.
_COUNT = text(
    """
    INSERT INTO usage_counts (user_id, action, window_start, used)
    VALUES (:user_id, :action, :window_start, 1)
    ON CONFLICT (user_id, action) DO UPDATE SET
        used = CASE WHEN usage_counts.window_start < excluded.window_start
                    THEN 1 ELSE usage_counts.used + 1 END,
        window_start = CASE WHEN usage_counts.window_start < excluded.window_start
                    THEN excluded.window_start ELSE usage_counts.window_start END
    RETURNING used
    """
).bindparams(bindparam("window_start", type_=DateTime(timezone=True)))


class LimitReachedError(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__("The limit for this action is used up.")
        # Seconds until the next window.
        self.retry_after = retry_after


def _limit(action: str) -> int:
    return {
        JOB_IMPORT: settings.job_import_hourly_limit,
        RESUME: settings.resume_hourly_limit,
    }[action]


def use(db: Session, user_id: str, action: str) -> None:
    """Count one use and commit it, or raise LimitReachedError.

    Call it before the slow work, so a use that then fails still counts. It commits
    ``db``, so call it with nothing else waiting to be saved.
    """
    limit = _limit(action)
    now = time.time()
    start = int(now // WINDOW_SECONDS) * WINDOW_SECONDS
    used = db.execute(_COUNT, {
        "user_id": user_id,
        "action": action,
        "window_start": datetime.fromtimestamp(start, timezone.utc),
    }).scalar_one()
    db.commit()
    if used > limit:
        raise LimitReachedError(max(1, math.ceil(start + WINDOW_SECONDS - now)))
