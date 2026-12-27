# Server side: model-w2-fast-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 189.4 a minute
- Tasks: 180, 422.0 a minute from the first start to the last
- An answer waited for its score: 4015 / 8259 / 8908
- A report waited after the last score: 6122 / 8248 / 8427
- Finish to report written: 17528 / 19048 / 19570
- Refused or failed: none

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.0, 12.9
- Most requests at once: 24 in all, 12 in one instance
- Wait for a thread: 2 / 16 / 67. Most threads in use: 10.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 25 | 25 x 404 | 1 / 2 / 2 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 70 / 171 / 311 |
| GET /api/reports/{session_id}/status | 505 | 505 x 200 | 80 / 196 / 411 |
| GET /api/sessions/ | 140 | 140 x 200 | 74 / 141 / 242 |
| GET /api/sessions/{session_id} | 505 | 505 x 200 | 81 / 200 / 374 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 233 / 432 / 528 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 77 / 147 / 327 |

## yns-worker

- Instances that got requests: 2, first at second 10.8, 10.9
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 6. Most threads in use: 9.0
- Time in Gemini: 2496 / 3776 / 4094. Most calls at once: 20. Calls: 90 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 90 | 90 x 200 | 3134 / 4267 / 4358 |
| POST /tasks/write-report | 90 | 90 x 200 | 2610 / 2732 / 2753 |

Database processor, one point a minute: 19%, 17%

## Instances started

None.
