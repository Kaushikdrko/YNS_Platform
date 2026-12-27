# Server side: test4-large-pool6-w4-2

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 114.0 a minute
- Tasks: 630, 845.3 a minute from the first start to the last
- An answer waited for its score: 14304 / 28182 / 29806
- A report waited after the last score: 16120 / 28180 / 29659
- Finish to report written: 38719 / 40206 / 40581
- Refused or failed: 6 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.1, 13.0
- Most requests at once: 25 in all, 11 in one instance
- Wait for a thread: 1 / 14 / 68. Most threads in use: 9.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 14 | 14 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 68 / 156 / 222 |
| GET /api/reports/{session_id}/status | 709 | 709 x 200 | 66 / 161 / 283 |
| GET /api/sessions/ | 140 | 140 x 200 | 70 / 152 / 230 |
| GET /api/sessions/{session_id} | 709 | 709 x 200 | 72 / 156 / 285 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 286 / 451 / 515 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 75 / 155 / 297 |

## yns-worker

- Instances that got requests: 4, first at second 10.8, 10.8, 10.8, 11.0
- Most requests at once: 40 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 20. Most threads in use: 9.0
- Time in Gemini: 2529 / 3971 / 4104. Most calls at once: 40. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2806 / 4170 / 4393 |
| POST /tasks/write-report | 102 | 96 x 200, 6 x 503 | 2491 / 2741 / 2826 |

Database processor, one point a minute: 26%, 23%

## Instances started

None.
