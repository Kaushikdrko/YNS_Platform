# Server side: test6-separate-3

Milliseconds are p50 / p95 / max.

- Reports written: 50 of 50 finishes, 16.4 a minute
- Tasks: 350, 116.2 a minute from the first start to the last
- An answer waited for its score: 83451 / 159004 / 167617
- A report waited after the last score: 191 / 229 / 1057
- Finish to report written: 89790 / 166975 / 172963
- Refused or failed: 1 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 31 in all, 19 in one instance
- Wait for a thread: 1 / 28 / 247. Most threads in use: 18.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 44 | 44 x 404 | 1 / 2 / 3 |
| GET /api/reports/{session_id} | 100 | 50 x 200, 50 x 404 | 73 / 454 / 775 |
| GET /api/reports/{session_id}/status | 666 | 666 x 200 | 71 / 284 / 1086 |
| GET /api/sessions/ | 140 | 140 x 200 | 71 / 171 / 393 |
| GET /api/sessions/{session_id} | 666 | 666 x 200 | 71 / 229 / 1029 |
| POST /api/sessions/{session_id}/finish | 50 | 50 x 200 | 376 / 843 / 1336 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 79 / 170 / 757 |

## yns-worker

- Instances that got requests: 1, first at second 11.2
- Most requests at once: 7 in all, 7 in one instance
- Wait for a thread: 0 / 2 / 24. Most threads in use: 6.0
- Time in Gemini: 2565 / 4004 / 4107. Most calls at once: 7. Calls: 300 x evaluate_answer ok, 50 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 300 | 300 x 200 | 2984 / 4217 / 4402 |
| POST /tasks/write-report | 52 | 51 x 200, 1 x 503 | 2559 / 2774 / 3039 |

Database processor, one point a minute: 7%, 10%, 11%, 8%, 6%

## Instances started

None.
