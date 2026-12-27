# Server side: test7-warm-1

Milliseconds are p50 / p95 / max.

- Reports written: 1 of 1 finishes, 8.5 a minute
- Tasks: 7, 82.4 a minute from the first start to the last
- An answer waited for its score: 319 / 417 / 417
- A report waited after the last score: 197 / 197 / 197
- Finish to report written: 7094 / 7094 / 7094
- Refused or failed: none

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.1
- Most requests at once: 2 in all, 2 in one instance
- Wait for a thread: 0 / 1 / 3. Most threads in use: 1.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 54 | 54 x 404 | 1 / 4 / 10 |
| GET /api/reports/{session_id} | 2 | 1 x 200, 1 x 404 | 69 / 109 / 109 |
| GET /api/reports/{session_id}/status | 4 | 4 x 200 | 84 / 86 / 86 |
| GET /api/sessions/{session_id} | 4 | 4 x 200 | 78 / 84 / 84 |
| POST /api/sessions/{session_id}/finish | 1 | 1 x 200 | 393 / 393 / 393 |

## yns-worker

- Instances that got requests: 3, first at second 1.3, 1.3, 1.3
- Most requests at once: 6 in all, 3 in one instance
- Wait for a thread: 0 / 1 / 1. Most threads in use: 2.0
- Time in Gemini: 2766 / 4012 / 4012. Most calls at once: 6. Calls: 6 x evaluate_answer ok, 1 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 6 | 6 x 200 | 2906 / 4345 / 4345 |
| POST /tasks/write-report | 1 | 1 x 200 | 2412 / 2412 / 2412 |

Database processor, one point a minute: 11%

## Instances started

None.
