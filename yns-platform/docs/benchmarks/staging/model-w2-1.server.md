# Server side: model-w2-1

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 192.1 a minute
- Tasks: 180, 424.3 a minute from the first start to the last
- An answer waited for its score: 3539 / 7988 / 8275
- A report waited after the last score: 5977 / 8287 / 8707
- Finish to report written: 16831 / 18735 / 19313
- Refused or failed: none

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 28 in all, 15 in one instance
- Wait for a thread: 1 / 42 / 160. Most threads in use: 14.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 4 | 4 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 59 / 272 / 435 |
| GET /api/reports/{session_id}/status | 498 | 498 x 200 | 77 / 310 / 495 |
| GET /api/sessions/ | 140 | 140 x 200 | 62 / 200 / 334 |
| GET /api/sessions/{session_id} | 498 | 498 x 200 | 72 / 308 / 478 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 290 / 544 / 798 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 67 / 205 / 435 |

## yns-worker

- Instances that got requests: 2, first at second 10.4, 10.7
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 4 / 18. Most threads in use: 9.0
- Time in Gemini: 2450 / 3863 / 4108. Most calls at once: 20. Calls: 90 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 90 | 90 x 200 | 3110 / 4333 / 4408 |
| POST /tasks/write-report | 90 | 90 x 200 | 2577 / 2769 / 2842 |

Database processor, one point a minute: 12%, 11%

## Instances started

- yns-api at second 19.4, AUTOSCALING, ready after 5.4 s
