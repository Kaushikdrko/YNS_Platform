# Server side: test1-w4-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 113.6 a minute
- Tasks: 630, 844.2 a minute from the first start to the last
- An answer waited for its score: 14349 / 28354 / 29888
- A report waited after the last score: 15530 / 27998 / 28747
- Finish to report written: 38751 / 40871 / 42140
- Refused or failed: 1 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.1, 0.1, 12.8
- Most requests at once: 35 in all, 25 in one instance
- Wait for a thread: 2 / 58 / 492. Most threads in use: 24.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 77 / 454 / 1390 |
| GET /api/reports/{session_id}/status | 702 | 702 x 200 | 70 / 422 / 2133 |
| GET /api/sessions/ | 140 | 140 x 200 | 66 / 219 / 2056 |
| GET /api/sessions/{session_id} | 702 | 702 x 200 | 68 / 365 / 2055 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 384 / 2284 / 3707 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 72 / 252 / 1862 |

## yns-worker

- Instances that got requests: 4, first at second 10.3, 10.4, 10.4, 10.4
- Most requests at once: 40 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 27. Most threads in use: 9.0
- Time in Gemini: 2521 / 3907 / 4108. Most calls at once: 40. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2815 / 4144 / 4660 |
| POST /tasks/write-report | 92 | 91 x 200, 1 x 503 | 2552 / 2733 / 2784 |

Database processor, one point a minute: 23%, 22%, 15%

## Instances started

None.
