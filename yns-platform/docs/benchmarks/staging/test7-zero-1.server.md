# Server side: test7-zero-1

Milliseconds are p50 / p95 / max.

- Reports written: 1 of 1 finishes, 3.0 a minute
- Tasks: 7, 79.4 a minute from the first start to the last
- An answer waited for its score: 12918 / 13130 / 13130
- A report waited after the last score: 366 / 366 / 366
- Finish to report written: 19971 / 19971 / 19971
- Refused or failed: none

## yns-api

- Instances that got requests: 1, first at second 15.9
- Most requests at once: 2 in all, 2 in one instance
- Wait for a thread: 1 / 3 / 3. Most threads in use: 1.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET /api/reports/{session_id} | 2 | 1 x 200, 1 x 404 | 76 / 81 / 81 |
| GET /api/reports/{session_id}/status | 6 | 6 x 200 | 92 / 115 / 115 |
| GET /api/sessions/{session_id} | 6 | 6 x 200 | 91 / 123 / 123 |
| POST /api/sessions/{session_id}/finish | 1 | 1 x 200 | 1012 / 1012 / 1012 |

## yns-worker

- Instances that got requests: 1, first at second 28.7
- Most requests at once: 6 in all, 6 in one instance
- Wait for a thread: 2 / 224 / 224. Most threads in use: 5.0
- Time in Gemini: 1966 / 3528 / 3528. Most calls at once: 6. Calls: 6 x evaluate_answer ok, 1 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 6 | 6 x 200 | 2418 / 4363 / 4363 |
| POST /tasks/write-report | 1 | 1 x 200 | 2654 / 2654 / 2654 |

Database processor, one point a minute: 4%, 5%

## Instances started

- yns-api at second 0.9, AUTOSCALING, ready after 15.0 s
- yns-worker at second 16.9, AUTOSCALING, ready after 11.8 s
