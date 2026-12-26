# Server side: test6-shared-3

Milliseconds are p50 / p95 / max.

- Reports written: 50 of 50 finishes, 29.0 a minute
- Tasks: 350, 208.5 a minute from the first start to the last
- An answer waited for its score: 36605 / 74454 / 79178
- A report waited after the last score: 46089 / 77062 / 77711
- Finish to report written: 92627 / 93744 / 93809
- Refused or failed: 4 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.1
- Most requests at once: 20 in all, 13 in one instance
- Wait for a thread: 1 / 8 / 76. Most threads in use: 12.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 41 | 41 x 404 | 1 / 1 / 2 |
| GET /api/reports/{session_id} | 100 | 50 x 200, 50 x 404 | 63 / 119 / 172 |
| GET /api/reports/{session_id}/status | 679 | 679 x 200 | 69 / 127 / 292 |
| GET /api/sessions/ | 140 | 140 x 200 | 72 / 114 / 304 |
| GET /api/sessions/{session_id} | 679 | 679 x 200 | 71 / 126 / 292 |
| POST /api/sessions/{session_id}/finish | 50 | 50 x 200 | 310 / 439 / 519 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 77 / 126 / 221 |

## yns-worker

- Instances that got requests: 1, first at second 11.0
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 6 / 62. Most threads in use: 9.0
- Time in Gemini: 2524 / 3974 / 4141. Most calls at once: 10. Calls: 300 x evaluate_answer ok, 50 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 300 | 300 x 200 | 2958 / 4278 / 5617 |
| POST /tasks/write-report | 58 | 54 x 200, 4 x 503 | 2476 / 2720 / 2740 |

Database processor, one point a minute: 10%, 11%, 7%

## Instances started

None.
