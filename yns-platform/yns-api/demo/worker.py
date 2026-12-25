"""``uvicorn demo.worker:app``: the real worker, with the demo's queue."""

from demo.setup import send_tasks_to_the_stand_in

send_tasks_to_the_stand_in()

from app.worker import app  # noqa: E402, F401
