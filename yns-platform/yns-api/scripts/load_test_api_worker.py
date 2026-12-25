"""The queue-mode parts of a load-test child, and the launcher of the real worker.

``python -m scripts.load_test_api_worker`` runs ``app.worker`` as
``load_test_api_server.py`` runs the API. In both children the app's tasks go to
the parent over the pipe, not to Cloud Tasks. The parent also hears of every
provider call, so a killed process can't lose the count.

``--hold call:report`` stops the first report call before it replies, and
``--hold save:score`` stops after a score's reply, before it is saved, so that the
parent can kill the worker at exactly that point.
"""

import threading
from contextvars import ContextVar
from types import SimpleNamespace
from typing import Any, Callable

HOLDS = ("call:score", "call:report", "save:score", "save:report")

# What the worker is working on, for counting repeated calls. The provider's thread
# gets a copy of the context.
_subject: ContextVar[str] = ContextVar("subject", default="other")


def send_tasks_to_parent(emit: Callable[[dict[str, Any]], None]) -> None:
    """Replace the app's session for Cloud Tasks, in this process only."""
    from app.services import scoring_queue

    def post(_url: str, *, json: dict[str, Any], **_timeouts: Any) -> SimpleNamespace:
        emit({"task": json["task"]})
        return SimpleNamespace(ok=True, status_code=200)

    session = SimpleNamespace(post=post)
    scoring_queue._get_session = lambda: session


def count_calls(
    provider: Any,
    emit: Callable[[dict[str, Any]], None],
    hold: str | None = None,
    *,
    block: Callable[[], Any] = threading.Event().wait,
) -> None:
    """Tell the parent of each provider call, and stop at ``hold`` the first time."""
    from app.api.reports import service as reports
    from app.api.sessions import scoring

    pending = [hold] if hold else []
    lock = threading.Lock()

    def stop_at(point: str) -> None:
        with lock:
            if point not in pending:
                return
            pending.remove(point)
        emit({"event": "holding", "at": point})
        block()

    generate = provider.generate_content

    def generate_content(**kwargs: Any) -> Any:
        subject = _subject.get()
        emit({"event": "call", "subject": subject})
        stop_at(f"call:{'report' if subject.startswith('report:') else 'score'}")
        return generate(**kwargs)

    provider.generate_content = generate_content

    score = scoring.score_queued_answer
    write = reports.write_queued_report
    save_score = scoring.save_score
    write_report = reports.write_report

    def score_queued_answer(session_id: str, turn_index: int, answer_version: int) -> str:
        _subject.set(f"score:{session_id}:{turn_index}:{answer_version}")
        return score(session_id, turn_index, answer_version)

    def write_queued_report(session_id: str) -> str:
        _subject.set(f"report:{session_id}")
        return write(session_id)

    def held_save_score(*args: Any, **kwargs: Any) -> Any:
        stop_at("save:score")
        return save_score(*args, **kwargs)

    def held_write_report(*args: Any, **kwargs: Any) -> Any:
        stop_at("save:report")
        return write_report(*args, **kwargs)

    scoring.score_queued_answer = score_queued_answer
    reports.write_queued_report = write_queued_report
    scoring.save_score = held_save_score
    reports.write_report = held_write_report


if __name__ == "__main__":
    from scripts.load_test_api_server import main

    main(role="worker")
