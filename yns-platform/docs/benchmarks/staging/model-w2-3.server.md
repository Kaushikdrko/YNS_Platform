# Server side: model-w2-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 143.0 a minute
- Tasks: 180, 306.7 a minute from the first start to the last
- An answer waited for its score: 5857 / 13107 / 13602
- A report waited after the last score: 10316 / 13094 / 13742
- Finish to report written: 23828 / 27677 / 28197
- Refused or failed: none

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.0, 12.3
- Most requests at once: 29 in all, 19 in one instance
- Wait for a thread: 1 / 31 / 117. Most threads in use: 17.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 79 / 246 / 314 |
| GET /api/reports/{session_id}/status | 576 | 576 x 200 | 70 / 283 / 604 |
| GET /api/sessions/ | 140 | 140 x 200 | 68 / 188 / 434 |
| GET /api/sessions/{session_id} | 576 | 576 x 200 | 76 / 284 / 612 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 245 / 504 / 655 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 72 / 196 / 390 |

## yns-worker

- Instances that got requests: 2, first at second 10.3, 10.5
- Most requests at once: 18 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 4. Most threads in use: 9.0
- Time in Gemini: 2435 / 3958 / 4093. Most calls at once: 17. Calls: 90 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 90 | 90 x 200 | 2892 / 4290 / 4477 |
| POST /tasks/write-report | 90 | 90 x 200 | 2582 / 2769 / 2798 |

Database processor, one point a minute: 14%, 15%

## Instances started

None.
