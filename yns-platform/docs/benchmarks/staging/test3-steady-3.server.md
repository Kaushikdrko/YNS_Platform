# Server side: test3-steady-3

Milliseconds are p50 / p95 / max.

- Reports written: 450 of 450 finishes, 29.8 a minute
- Tasks: 3150, 209.4 a minute from the first start to the last
- An answer waited for its score: 256 / 11081 / 50285
- A report waited after the last score: 228 / 7400 / 22919
- Finish to report written: 7381 / 26584 / 55082
- Refused or failed: 21 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 504.7
- Most requests at once: 16 in all, 11 in one instance
- Wait for a thread: 1 / 5 / 244. Most threads in use: 7.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 60 | 60 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 900 | 450 x 200, 450 x 404 | 53 / 84 / 864 |
| GET /api/reports/{session_id}/status | 1926 | 1926 x 200 | 59 / 96 / 614 |
| GET /api/sessions/ | 1860 | 1860 x 200 | 60 / 91 / 623 |
| GET /api/sessions/{session_id} | 1926 | 1926 x 200 | 63 / 99 / 584 |
| POST /api/sessions/{session_id}/finish | 450 | 450 x 200 | 261 / 335 / 1028 |
| POST /api/sessions/{session_id}/turns | 4650 | 4650 x 200 | 63 / 92 / 624 |

## yns-worker

- Instances that got requests: 4, first at second 31.2, 71.3, 76.5, 107.0
- Most requests at once: 27 in all, 10 in one instance
- Wait for a thread: 0 / 2 / 213. Most threads in use: 9.0
- Time in Gemini: 2546 / 3954 / 4117. Most calls at once: 25. Calls: 2700 x evaluate_answer ok, 450 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 2700 | 2700 x 200 | 2835 / 4223 / 4526 |
| POST /tasks/write-report | 492 | 471 x 200, 21 x 503 | 2545 / 2737 / 2850 |

Database processor, one point a minute: 5%, 9%, 14%, 18%, 17%, 12%, 12%, 12%, 13%, 17%, 17%, 13%, 13%, 12%, 13%, 17%, 12%

## Instances started

- yns-worker at second 66.7, AUTOSCALING, ready after 4.6 s
- yns-worker at second 70.3, AUTOSCALING, ready after 6.1 s
- yns-worker at second 97.2, AUTOSCALING, ready after 9.8 s
- yns-api at second 489.0, AUTOSCALING, ready after 15.7 s
