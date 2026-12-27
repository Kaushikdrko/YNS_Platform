# Server side: drill-lost-tasks

Milliseconds are p50 / p95 / max.

- Reports written: 32 of 40 finishes, 108.7 a minute. Those that the sweep queued again are not in this count
- Tasks: 52, 209.5 a minute from the first start to the last
- An answer waited for its score: 817 / 6510 / 6530
- A report waited after the last score: 7435 / 9072 / 9073
- Finish to report written: 11238 / 15758 / 17164
- Refused or failed: none
- Logged by the app: nothing unusual

## yns-api

- Instances that got requests: 1, first at second 3.8
- Most requests at once: 17 in all, 17 in one instance
- Wait for a thread: 1 / 66 / 147. Most threads in use: 16.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /api/sessions/{session_id}/finish | 40 | 40 x 200 | 283 / 912 / 924 |

## yns-worker

- Instances that got requests: 1, first at second 4.4
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 2 / 16. Most threads in use: 9.0
- Time in Gemini: 2421 / 3965 / 4028. Most calls at once: 10. Calls: 20 x evaluate_answer ok, 40 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 20 | 20 x 200 | 2795 / 4295 / 4302 |
| POST /tasks/sweep | 1 | 1 x 200 | 1449 / 1449 / 1449 |
| POST /tasks/write-report | 40 | 40 x 200 | 2532 / 2717 / 2746 |

Database processor, one point a minute: 12%, 9%, 7%, 13%

## Instances started

None.
