# Server side: test7-warm-3

Milliseconds are p50 / p95 / max.

- Reports written: 1 of 1 finishes, 8.8 a minute
- Tasks: 7, 86.8 a minute from the first start to the last
- An answer waited for its score: 345 / 438 / 438
- A report waited after the last score: 119 / 119 / 119
- Finish to report written: 6843 / 6843 / 6843
- Refused or failed: none

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 2 in all, 2 in one instance
- Wait for a thread: 0 / 1 / 5. Most threads in use: 1.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 43 | 43 x 404 | 1 / 1 / 3 |
| GET /api/reports/{session_id} | 2 | 1 x 200, 1 x 404 | 77 / 79 / 79 |
| GET /api/reports/{session_id}/status | 4 | 4 x 200 | 82 / 94 / 94 |
| GET /api/sessions/{session_id} | 4 | 4 x 200 | 84 / 92 / 92 |
| POST /api/sessions/{session_id}/finish | 1 | 1 x 200 | 417 / 417 / 417 |

## yns-worker

- Instances that got requests: 2, first at second 1.1, 1.1
- Most requests at once: 6 in all, 3 in one instance
- Wait for a thread: 0 / 1 / 1. Most threads in use: 2.0
- Time in Gemini: 2622 / 3887 / 3887. Most calls at once: 6. Calls: 6 x evaluate_answer ok, 1 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 6 | 6 x 200 | 2749 / 4125 / 4125 |
| POST /tasks/write-report | 1 | 1 x 200 | 2356 / 2356 / 2356 |

Database processor, one point a minute: 5%

## Instances started

None.
