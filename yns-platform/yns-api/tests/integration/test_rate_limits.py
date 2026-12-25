"""Simultaneous counting of per-student limits, on real Postgres."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.services import rate_limits

pytestmark = pytest.mark.database


def parameters(user_id):
    return {
        "user_id": user_id,
        "action": rate_limits.JOB_IMPORT,
        "window_start": datetime.fromtimestamp(7200, timezone.utc),
    }


def test_the_second_connection_waits_and_counts_the_first(database):
    user_id = str(uuid.uuid4())
    sessions = sessionmaker(bind=database)
    with sessions() as first, sessions() as second, ThreadPoolExecutor(1) as pool:
        # Once when the row is new, and once when it exists.
        for expected in (1, 3):
            assert first.execute(rate_limits._COUNT, parameters(user_id)).scalar_one() == expected
            waiting = pool.submit(
                lambda: second.execute(rate_limits._COUNT, parameters(user_id)).scalar_one()
            )
            with pytest.raises(TimeoutError):
                waiting.result(timeout=0.3)
            first.commit()
            assert waiting.result(timeout=5) == expected + 1
            second.commit()


def test_simultaneous_uses_let_exactly_the_limit_through(database, monkeypatch):
    monkeypatch.setattr(rate_limits, "settings", replace(
        rate_limits.settings, job_import_hourly_limit=5,
    ))
    monkeypatch.setattr(rate_limits.time, "time", lambda: 7200.0)
    sessions = sessionmaker(bind=database)
    user_id = str(uuid.uuid4())
    start = threading.Barrier(12)

    def use(_):
        start.wait()
        with sessions() as db:
            try:
                rate_limits.use(db, user_id, rate_limits.JOB_IMPORT)
            except rate_limits.LimitReachedError:
                return False
        return True

    with ThreadPoolExecutor(12) as pool:
        assert sum(pool.map(use, range(12))) == 5
