# Server side: test6-shared-2

Milliseconds are p50 / p95 / max.

- Reports written: 50 of 50 finishes, 29.9 a minute
- Tasks: 350, 214.6 a minute from the first start to the last
- An answer waited for its score: 37637 / 72015 / 75540
- A report waited after the last score: 41927 / 71627 / 73317
- Finish to report written: 89077 / 90363 / 90512
- Refused or failed: 1 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 20 in all, 12 in one instance
- Wait for a thread: 1 / 11 / 102. Most threads in use: 11.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 9 | 9 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 100 | 50 x 200, 50 x 404 | 70 / 211 / 295 |
| GET /api/reports/{session_id}/status | 640 | 640 x 200 | 70 / 157 / 411 |
| GET /api/sessions/ | 140 | 140 x 200 | 72 / 116 / 252 |
| GET /api/sessions/{session_id} | 640 | 640 x 200 | 71 / 140 / 370 |
| POST /api/sessions/{session_id}/finish | 50 | 50 x 200 | 327 / 585 / 622 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 77 / 121 / 349 |

## yns-worker

- Instances that got requests: 1, first at second 10.5
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 3 / 44. Most threads in use: 9.0
- Time in Gemini: 2536 / 3847 / 4102. Most calls at once: 10. Calls: 300 x evaluate_answer ok, 50 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 300 | 300 x 200 | 2834 / 4109 / 4551 |
| POST /tasks/write-report | 51 | 50 x 200, 1 x 503 | 2577 / 2677 / 2727 |

Database processor, one point a minute: 10%, 15%, 12%, 10%

## Instances started

None.
