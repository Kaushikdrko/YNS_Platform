# Server side: test1-w4-1

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 80.1 a minute
- Tasks: 630, 584.4 a minute from the first start to the last
- An answer waited for its score: 25900 / 45734 / 48935
- A report waited after the last score: 25422 / 42127 / 46690
- Finish to report written: 59230 / 62496 / 63133
- Refused or failed: 4 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.1, 0.2, 13.5
- Most requests at once: 42 in all, 35 in one instance
- Wait for a thread: 2 / 32 / 486. Most threads in use: 34.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 29 | 29 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 68 / 242 / 916 |
| GET /api/reports/{session_id}/status | 897 | 897 x 200 | 71 / 341 / 1464 |
| GET /api/sessions/ | 140 | 140 x 200 | 71 / 207 / 1003 |
| GET /api/sessions/{session_id} | 897 | 897 x 200 | 73 / 335 / 1449 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 326 / 1315 / 1755 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 78 / 156 / 1218 |

## yns-worker

- Instances that got requests: 6, first at second 11.1, 11.3, 17.9, 29.5, 30.3, 32.0
- Most requests at once: 40 in all, 10 in one instance
- Wait for a thread: 0 / 2 / 35. Most threads in use: 9.0
- Time in Gemini: 2567 / 3973 / 4105. Most calls at once: 40. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2912 / 4200 / 4721 |
| POST /tasks/write-report | 97 | 93 x 200, 4 x 503 | 2540 / 2718 / 2748 |

Database processor, one point a minute: 12%, 23%, 26%

## Instances started

- yns-worker at second 12.6, AUTOSCALING, ready after 19.4 s
- yns-worker at second 12.9, AUTOSCALING, ready after 4.9 s
- yns-worker at second 15.3, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after 15.0 s
- yns-worker at second 17.1, AUTOSCALING, ready after 12.4 s
