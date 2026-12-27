# Server side: drill-database-1

Milliseconds are p50 / p95 / max.

- Reports written: 20 of 20 finishes, 8.9 a minute. Those that the sweep queued again are not in this count
- Tasks: 140, 63.4 a minute from the first start to the last
- An answer waited for its score: 33796 / 57719 / 121210
- A report waited after the last score: 11829 / 56991 / 57222
- Finish to report written: 60334 / 71851 / 127204
- Refused or failed: 10 x yns-api 500, 45 x yns-worker 503
- Logged by the app: 3 x lease_replaced, 39 x scoring_postponed

## yns-api

- Instances that got requests: 1, first at second 2.2
- Most requests at once: 7 in all, 7 in one instance
- Wait for a thread: 1 / 5 / 22. Most threads in use: 6.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /api/sessions/{session_id}/finish | 20 | 20 x 200 | 341 / 482 / 506 |
| POST /api/sessions/{session_id}/turns | 305 | 295 x 200, 10 x 500 | 88 / 131 / 194 |

## yns-worker

- Instances that got requests: 1, first at second 2.6
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 3. Most threads in use: 9.0
- Time in Gemini: 2478 / 3873 / 4060. Most calls at once: 10. Calls: 123 x evaluate_answer ok, 20 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 163 | 120 x 200, 43 x 503 | 2217 / 4062 / 4247 |
| POST /tasks/sweep | 1 | 1 x 200 | 1226 / 1226 / 1226 |
| POST /tasks/write-report | 22 | 20 x 200, 2 x 503 | 2458 / 2721 / 2737 |

Database processor, one point a minute: 13%, 21%, 19%

## Instances started

None.
