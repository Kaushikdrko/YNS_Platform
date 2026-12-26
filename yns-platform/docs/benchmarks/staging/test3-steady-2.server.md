# Server side: test3-steady-2

Milliseconds are p50 / p95 / max.

- Reports written: 450 of 450 finishes, 29.9 a minute
- Tasks: 3150, 209.5 a minute from the first start to the last
- An answer waited for its score: 367 / 10742 / 30339
- A report waited after the last score: 212 / 6141 / 26522
- Finish to report written: 7500 / 24345 / 49279
- Refused or failed: 21 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 124.1
- Most requests at once: 26 in all, 20 in one instance
- Wait for a thread: 2 / 37 / 960. Most threads in use: 19.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 50 | 50 x 404 | 1 / 5 / 11 |
| GET /api/reports/{session_id} | 900 | 450 x 200, 450 x 404 | 76 / 369 / 2341 |
| GET /api/reports/{session_id}/status | 1902 | 1902 x 200 | 92 / 322 / 2677 |
| GET /api/sessions/ | 1860 | 1860 x 200 | 86 / 332 / 2359 |
| GET /api/sessions/{session_id} | 1902 | 1902 x 200 | 94 / 395 / 2625 |
| POST /api/sessions/{session_id}/finish | 450 | 450 x 200 | 325 / 752 / 3575 |
| POST /api/sessions/{session_id}/turns | 4650 | 4650 x 200 | 90 / 306 / 3096 |

## yns-worker

- Instances that got requests: 4, first at second 31.3, 72.1, 83.3, 83.3
- Most requests at once: 30 in all, 10 in one instance
- Wait for a thread: 0 / 2 / 284. Most threads in use: 9.0
- Time in Gemini: 2546 / 3930 / 4117. Most calls at once: 28. Calls: 2700 x evaluate_answer ok, 450 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 2700 | 2700 x 200 | 2887 / 4208 / 5935 |
| POST /tasks/write-report | 492 | 471 x 200, 21 x 503 | 2547 / 2731 / 3191 |

Database processor, one point a minute: 6%, 10%, 14%, 14%, 13%, 13%, 17%, 16%, 12%, 12%, 12%, 13%, 18%, 17%, 12%, 12%, 8%

## Instances started

- yns-worker at second 66.9, AUTOSCALING, ready after 5.1 s
- yns-worker at second 72.2, AUTOSCALING, ready after 11.1 s
- yns-worker at second 73.8, AUTOSCALING, ready after 9.5 s
- yns-api at second 106.7, AUTOSCALING, ready after 17.3 s
