# Server side: test7-warm-2

Milliseconds are p50 / p95 / max.

- Reports written: 1 of 1 finishes, 9.1 a minute
- Tasks: 7, 92.5 a minute from the first start to the last
- An answer waited for its score: 340 / 432 / 432
- A report waited after the last score: 172 / 172 / 172
- Finish to report written: 6592 / 6592 / 6592
- Refused or failed: none

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 2 in all, 2 in one instance
- Wait for a thread: 0 / 1 / 1. Most threads in use: 1.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 13 | 13 x 404 | 1 / 2 / 2 |
| GET /api/reports/{session_id} | 2 | 1 x 200, 1 x 404 | 81 / 88 / 88 |
| GET /api/reports/{session_id}/status | 4 | 4 x 200 | 81 / 101 / 101 |
| GET /api/sessions/{session_id} | 4 | 4 x 200 | 95 / 106 / 106 |
| POST /api/sessions/{session_id}/finish | 1 | 1 x 200 | 412 / 412 / 412 |

## yns-worker

- Instances that got requests: 3, first at second 0.6, 0.6, 0.7
- Most requests at once: 6 in all, 3 in one instance
- Wait for a thread: 0 / 3 / 3. Most threads in use: 2.0
- Time in Gemini: 2212 / 3613 / 3613. Most calls at once: 6. Calls: 6 x evaluate_answer ok, 1 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 6 | 6 x 200 | 2220 / 3870 / 3870 |
| POST /tasks/write-report | 1 | 1 x 200 | 2375 / 2375 / 2375 |

Database processor, one point a minute: 11%, 5%

## Instances started

None.
