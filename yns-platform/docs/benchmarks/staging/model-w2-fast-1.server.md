# Server side: model-w2-fast-1

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 147.8 a minute
- Tasks: 180, 317.1 a minute from the first start to the last
- An answer waited for its score: 6364 / 13270 / 13602
- A report waited after the last score: 11122 / 13621 / 13988
- Finish to report written: 23746 / 26449 / 26711
- Refused or failed: none

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.1, 27.3
- Most requests at once: 37 in all, 20 in one instance
- Wait for a thread: 2 / 49 / 175. Most threads in use: 19.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 42 | 42 x 404 | 1 / 2 / 2 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 73 / 329 / 1162 |
| GET /api/reports/{session_id}/status | 574 | 574 x 200 | 82 / 401 / 1171 |
| GET /api/sessions/ | 140 | 140 x 200 | 69 / 249 / 638 |
| GET /api/sessions/{session_id} | 561 | 561 x 200 | 79 / 369 / 1076 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 400 / 810 / 1216 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 76 / 301 / 1103 |

## yns-worker

- Instances that got requests: 2, first at second 11.0, 11.3
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 7. Most threads in use: 9.0
- Time in Gemini: 2396 / 3720 / 4061. Most calls at once: 20. Calls: 90 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 90 | 90 x 200 | 2830 / 4181 / 4292 |
| POST /tasks/write-report | 90 | 90 x 200 | 2516 / 2729 / 2819 |

Database processor, one point a minute: 11%, 12%

## Instances started

- yns-api at second 16.1, AUTOSCALING, ready after 11.2 s
