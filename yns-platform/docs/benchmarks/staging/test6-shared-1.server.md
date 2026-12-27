# Server side: test6-shared-1

Milliseconds are p50 / p95 / max.

- Reports written: 50 of 50 finishes, 29.6 a minute
- Tasks: 350, 212.3 a minute from the first start to the last
- An answer waited for its score: 37809 / 72329 / 77000
- A report waited after the last score: 43855 / 73172 / 76523
- Finish to report written: 90256 / 91383 / 91473
- Refused or failed: 1 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 21 in all, 15 in one instance
- Wait for a thread: 2 / 24 / 121. Most threads in use: 14.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 5 | 5 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 100 | 50 x 200, 50 x 404 | 72 / 236 / 402 |
| GET /api/reports/{session_id}/status | 639 | 639 x 200 | 77 / 235 / 418 |
| GET /api/sessions/ | 140 | 140 x 200 | 74 / 208 / 510 |
| GET /api/sessions/{session_id} | 639 | 639 x 200 | 77 / 226 / 524 |
| POST /api/sessions/{session_id}/finish | 50 | 50 x 200 | 380 / 669 / 726 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 80 / 186 / 467 |

## yns-worker

- Instances that got requests: 1, first at second 10.5
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 6. Most threads in use: 9.0
- Time in Gemini: 2622 / 3928 / 4105. Most calls at once: 10. Calls: 300 x evaluate_answer ok, 50 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 300 | 300 x 200 | 2929 / 4093 / 4296 |
| POST /tasks/write-report | 51 | 50 x 200, 1 x 503 | 2495 / 2675 / 2696 |

Database processor, one point a minute: 11%, 11%, 7%

## Instances started

None.
