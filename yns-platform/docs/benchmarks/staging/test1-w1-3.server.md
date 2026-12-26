# Server side: test1-w1-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 30.2 a minute
- Tasks: 630, 214.2 a minute from the first start to the last
- An answer waited for its score: 73188 / 135025 / 142350
- A report waited after the last score: 79979 / 137904 / 141432
- Finish to report written: 162718 / 168484 / 169254
- Refused or failed: 2 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.2, 35.3
- Most requests at once: 62 in all, 35 in one instance
- Wait for a thread: 2 / 78 / 403. Most threads in use: 33.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 2 | 2 x 404 | 0 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 72 / 706 / 972 |
| GET /api/reports/{session_id}/status | 1795 | 1795 x 200 | 68 / 516 / 1222 |
| GET /api/sessions/ | 140 | 140 x 200 | 75 / 573 / 972 |
| GET /api/sessions/{session_id} | 1781 | 1781 x 200 | 71 / 425 / 1197 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 535 / 1739 / 2083 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 77 / 573 / 1207 |

## yns-worker

- Instances that got requests: 1, first at second 10.4
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 53. Most threads in use: 9.0
- Time in Gemini: 2527 / 3963 / 4105. Most calls at once: 10. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2763 / 4182 / 4463 |
| POST /tasks/write-report | 94 | 92 x 200, 2 x 503 | 2551 / 2736 / 2817 |

Database processor, one point a minute: 17%, 19%, 15%, 12%, 9%

## Instances started

- yns-api at second 19.6, AUTOSCALING, ready after 15.6 s
