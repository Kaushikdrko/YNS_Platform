"""Total time each AI task may take, in seconds, over all attempts and waits.

A request that runs several tasks can take the sum of their limits. Measured on
24 December 2026 over three interviews: scoring took 1.3 to 4.1 seconds, planning
3.9 to 4.6 and reports 2.2 to 2.6. The other tasks' limits are estimates.
"""

TASK_TIME_LIMITS: dict[str, float] = {
    # The student is waiting mid-interview. The browser gives up after 10 seconds.
    "interviewer_reply": 6,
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
    "company_research": 8,
}

# The most one attempt may take, for tasks that have been measured. A stalled call
# is given up while there is still time for another: one scoring call hung for 28.6
# of its 30 seconds. An abandoned call may still be billed.
ATTEMPT_TIME_LIMITS: dict[str, float] = {
    "evaluate_answer": 12,
    "plan_session": 20,
    "write_report": 25,
}
