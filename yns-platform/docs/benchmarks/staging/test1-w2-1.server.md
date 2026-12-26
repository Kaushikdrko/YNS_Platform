# Server side: test1-w2-1

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 59.5 a minute
- Tasks: 630, 428.5 a minute from the first start to the last
- An answer waited for its score: 32385 / 63977 / 67591
- A report waited after the last score: 38545 / 64723 / 66953
- Finish to report written: 80018 / 80972 / 81384
- Refused or failed: 1 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.1, 16.2
- Most requests at once: 40 in all, 21 in one instance
- Wait for a thread: 2 / 34 / 255. Most threads in use: 20.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 25 | 25 x 404 | 1 / 3 / 4 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 64 / 396 / 533 |
| GET /api/reports/{session_id}/status | 1061 | 1061 x 200 | 67 / 291 / 677 |
| GET /api/sessions/ | 140 | 140 x 200 | 71 / 231 / 574 |
| GET /api/sessions/{session_id} | 1061 | 1061 x 200 | 68 / 210 / 687 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 563 / 1024 / 1121 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 76 / 323 / 743 |

## yns-worker

- Instances that got requests: 2, first at second 11.0, 11.0
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 4. Most threads in use: 9.0
- Time in Gemini: 2520 / 3951 / 4105. Most calls at once: 20. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2828 / 4153 / 4351 |
| POST /tasks/write-report | 92 | 91 x 200, 1 x 503 | 2513 / 2730 / 2755 |

Database processor, one point a minute: 17%, 21%

## Instances started

None.
