"""Total time each AI task may take, in seconds, over all attempts and waits.

These are estimates, to be replaced with measured values in item 5 step 8. A
request that runs several tasks can take the sum of their limits.
"""

TASK_TIME_LIMITS: dict[str, float] = {
    # The student is waiting mid-conversation for a short reply.
    "interviewer_reply": 15,
    # One answer, a small structured result.
    "evaluate_answer": 30,
    # A whole question set, written from the profile and resume.
    "plan_session": 45,
    # The longest output, built from every turn.
    "write_report": 60,
    # Runs inside session start, ahead of planning.
    "parse_job_posting": 30,
    # A PDF input, which is slower to read than text.
    "parse_resume": 60,
    # Up to 50,000 characters of page text, copied back out in part.
    "import_job_posting": 45,
}
