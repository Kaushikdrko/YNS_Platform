# Server side: test4-small-pool6-w4-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 115.6 a minute
- Tasks: 630, 861.5 a minute from the first start to the last
- An answer waited for its score: 13876 / 28215 / 29315
- A report waited after the last score: 15754 / 26101 / 27341
- Finish to report written: 37933 / 39476 / 39740
- Refused or failed: 2 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.1
- Most requests at once: 73 in all, 73 in one instance
- Wait for a thread: 13 / 1063 / 2626. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 26 | 26 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 719 / 5337 / 8215 |
| GET /api/reports/{session_id}/status | 690 | 690 x 200 | 218 / 2348 / 10035 |
| GET /api/sessions/ | 140 | 140 x 200 | 101 / 3730 / 9691 |
| GET /api/sessions/{session_id} | 690 | 690 x 200 | 193 / 3866 / 8470 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 1138 / 2277 / 3201 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 110 / 3706 / 7915 |

## yns-worker

- Instances that got requests: 4, first at second 11.0, 11.0, 11.0, 11.1
- Most requests at once: 40 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 14. Most threads in use: 9.0
- Time in Gemini: 2523 / 3941 / 4117. Most calls at once: 40. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2785 / 4143 / 4477 |
| POST /tasks/write-report | 94 | 92 x 200, 2 x 503 | 2541 / 2773 / 3074 |

Database processor, one point a minute: 22%, 31%

## Instances started

None.
