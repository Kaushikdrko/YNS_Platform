# Server side: test3-steady-1

Milliseconds are p50 / p95 / max.

- Reports written: 450 of 450 finishes, 29.9 a minute
- Tasks: 3150, 209.6 a minute from the first start to the last
- An answer waited for its score: 263 / 10701 / 30510
- A report waited after the last score: 205 / 8908 / 29668
- Finish to report written: 7252 / 27347 / 48848
- Refused or failed: 14 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 9 in all, 9 in one instance
- Wait for a thread: 1 / 5 / 62. Most threads in use: 7.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 11 | 11 x 404 | 1 / 4 / 4 |
| GET /api/reports/{session_id} | 900 | 450 x 200, 450 x 404 | 55 / 91 / 207 |
| GET /api/reports/{session_id}/status | 1924 | 1924 x 200 | 62 / 97 / 301 |
| GET /api/sessions/ | 1860 | 1860 x 200 | 63 / 96 / 266 |
| GET /api/sessions/{session_id} | 1924 | 1924 x 200 | 65 / 102 / 345 |
| POST /api/sessions/{session_id}/finish | 450 | 450 x 200 | 255 / 339 / 466 |
| POST /api/sessions/{session_id}/turns | 4650 | 4650 x 200 | 67 / 95 / 275 |

## yns-worker

- Instances that got requests: 5, first at second 30.5, 71.3, 80.1, 80.2, 104.5
- Most requests at once: 30 in all, 10 in one instance
- Wait for a thread: 0 / 2 / 288. Most threads in use: 9.0
- Time in Gemini: 2547 / 3951 / 4128. Most calls at once: 30. Calls: 2700 x evaluate_answer ok, 450 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 2700 | 2700 x 200 | 2846 / 4192 / 4651 |
| POST /tasks/write-report | 478 | 464 x 200, 14 x 503 | 2537 / 2739 / 2978 |

Database processor, one point a minute: 5%, 7%, 17%, 19%, 13%, 12%, 12%, 12%, 17%, 17%, 13%, 12%, 12%, 12%, 12%, 18%, 14%

## Instances started

- yns-worker at second 66.0, AUTOSCALING, ready after 5.2 s
- yns-worker at second 70.1, AUTOSCALING, ready after 10.1 s
- yns-worker at second 70.2, AUTOSCALING, ready after 9.9 s
- yns-worker at second 95.3, AUTOSCALING, ready after 9.1 s
