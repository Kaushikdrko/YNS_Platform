"""``python -m demo.check``: signs in and runs a whole interview through the API.

It covers what a broken demo would get wrong: the emulator with the Admin SDK's
revoked-token check, who may see what, and one report from sign-in to finish. It adds
one student, "Demo Check", each time.
"""

import os
import time
import uuid
from typing import Any

import httpx
from firebase_admin import auth as firebase_auth

from app.middleware.auth import get_firebase_app
from demo.accounts import CHAMPION, NEW_STUDENT, PASSWORD, PRACTICED_STUDENT
from demo.setup import require_demo

API_URL = os.getenv("DEMO_API_URL", "http://127.0.0.1:8080")
# Longer than a report's 120-second lease, so a worker killed on the way is covered.
REPORT_SECONDS = 300
VAGUE = "I like helping people."
CONCRETE = "Last week I called four families because they had stopped coming, and two came back."


def expect(name: str, found: Any, wanted: Any) -> None:
    if found != wanted:
        raise SystemExit(f"FAILED  {name}: expected {wanted}, got {found}")
    print(f"ok      {name}", flush=True)


def sign_in(email: str) -> str:
    """As the browser does. The reply's token has no signature."""
    response = httpx.post(
        f"http://{os.environ['FIREBASE_AUTH_EMULATOR_HOST']}/identitytoolkit.googleapis.com/v1/"
        "accounts:signInWithPassword?key=demo",
        json={"email": email, "password": PASSWORD, "returnSecureToken": True}, trust_env=False,
    )
    response.raise_for_status()
    return response.json()["idToken"]


class Browser:
    def __init__(self, token: str | None) -> None:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._http = httpx.Client(base_url=API_URL, headers=headers, timeout=60, trust_env=False)

    def status(self, path: str) -> int:
        return self._http.get(path).status_code

    def get(self, path: str) -> Any:
        response = self._http.get(path)
        response.raise_for_status()
        return response.json()

    def post(self, path: str, **body: Any) -> Any:
        response = self._http.post(path, **body)
        response.raise_for_status()
        return response.json()


def check_access() -> None:
    new, practiced, champion = (
        Browser(sign_in(account.email)) for account in (NEW_STUDENT, PRACTICED_STUDENT, CHAMPION)
    )
    sessions = practiced.get("/api/sessions/")["sessions"]
    expect("the practiced student has past interviews", len(sessions) >= 3, True)
    session = sessions[0]["session_id"]
    for path in (f"/api/sessions/{session}", f"/api/reports/{session}"):
        kind = path.split("/")[2]
        expect(f"a student can open their own {kind}", practiced.status(path), 200)
        expect(f"another student can't open those {kind}", new.status(path), 403)
        expect(f"nobody can without signing in ({kind})", Browser(None).status(path), 401)
    expect("a made-up token is refused", Browser("made.up.token").status("/api/sessions/"), 401)
    expect("a student can't open the Champion dashboard", practiced.status("/api/champion/students"), 403)
    expect("the Champion can", champion.status("/api/champion/students"), 200)


def check_revoked_token(uid: str, email: str) -> None:
    browser = Browser(sign_in(email))
    expect("a new token works", browser.status("/api/sessions/"), 200)
    # Token times are whole seconds.
    time.sleep(1.5)
    firebase_auth.revoke_refresh_tokens(uid, app=get_firebase_app())
    expect("a revoked token is refused", browser.status("/api/sessions/"), 401)


def check_interview(browser: Browser) -> None:
    saved = browser.post("/api/onboarding/submit", data={"payload": (
        '{"name": "Demo Check", "user_type": "college", "career_profile": {"major": "Biology", '
        '"target_field": "Public health", "target_level": "internship"}}'
    )})
    expect("onboarding is saved", saved["success"], True)
    created = browser.post("/api/sessions/", json={"session_type": "behavioral"},
                           headers={"Idempotency-Key": str(uuid.uuid4())})
    session = f"/api/sessions/{created['session_id']}"
    questions = created["session_plan"]["questions"]
    asked = []
    for index in range(len(questions)):
        text = VAGUE if index == 0 else CONCRETE
        turn = browser.post(f"{session}/turns", json={
            "turn_index": index, "answer_text": text, "base_version": 0,
        })
        turn = browser.post(f"{session}/turns/{index}/follow-up", json={
            "answer_version": turn["answer_version"],
        })["turn"]
        if turn["follow_up"]:
            asked.append(index)
            browser.post(f"{session}/turns/{index}/follow-up/reply", json={
                "reply_text": "I called one family myself.", "base_version": turn["answer_version"],
            })
    expect("only the vague answer gets a follow-up", asked, [0])
    browser.post(f"{session}/finish")

    report = f"/api/reports/{created['session_id']}"
    started = time.monotonic()
    while (status := browser.get(f"{report}/status")["status"]) == "pending":
        if time.monotonic() - started > REPORT_SECONDS:
            break
        time.sleep(1)
    expect("the worker writes the report", status, "ready")
    print(f"        {time.monotonic() - started:.0f} s after finishing", flush=True)
    written = browser.get(report)
    expect("the report covers every answer", written["unscored_turns"], [])
    quotes = [point["quote"] for point in written["report"]["strengths"]]
    expect("the report quotes the student", bool(quotes) and all(
        quote and any(quote in text for text in (VAGUE, CONCRETE, "I called one family myself."))
        for quote in quotes
    ), True)


def main() -> None:
    require_demo()
    check_access()
    uid = str(uuid.uuid4())
    email = f"check-{uid[:8]}@example.com"
    firebase_auth.create_user(
        uid=uid, email=email, password=PASSWORD, email_verified=True, app=get_firebase_app()
    )
    check_interview(Browser(sign_in(email)))
    check_revoked_token(uid, email)
    print("The demo works.")


if __name__ == "__main__":
    main()
