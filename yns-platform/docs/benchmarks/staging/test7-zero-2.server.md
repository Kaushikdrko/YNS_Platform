# Server side: test7-zero-2

Milliseconds are p50 / p95 / max.

- Reports written: 1 of 1 finishes, 4.6 a minute
- Tasks: 7, 79.6 a minute from the first start to the last
- An answer waited for its score: 6184 / 6188 / 6188
- A report waited after the last score: 274 / 274 / 274
- Finish to report written: 13021 / 13021 / 13021
- Refused or failed: none

## yns-api

- Instances that got requests: 1, first at second 10.1
- Most requests at once: 2 in all, 2 in one instance
- Wait for a thread: 2 / 11 / 11. Most threads in use: 1.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET /api/reports/{session_id} | 2 | 1 x 200, 1 x 404 | 103 / 106 / 106 |
| GET /api/reports/{session_id}/status | 5 | 5 x 200 | 120 / 177 / 177 |
| GET /api/sessions/{session_id} | 5 | 5 x 200 | 125 / 159 / 159 |
| POST /api/sessions/{session_id}/finish | 1 | 1 x 200 | 1270 / 1270 / 1270 |

## yns-worker

- Instances that got requests: 1, first at second 16.1
- Most requests at once: 6 in all, 6 in one instance
- Wait for a thread: 215 / 238 / 238. Most threads in use: 5.0
- Time in Gemini: 2374 / 3546 / 3546. Most calls at once: 6. Calls: 6 x evaluate_answer ok, 1 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 6 | 6 x 200 | 2861 / 4303 / 4303 |
| POST /tasks/write-report | 1 | 1 x 200 | 2515 / 2515 / 2515 |

Database processor, one point a minute: 5%, 6%

## Instances started

- yns-api at second 0.8, AUTOSCALING, ready after 9.2 s
- yns-worker at second 11.3, AUTOSCALING, ready after 4.7 s
