# Server side: test5-limit20-3

Milliseconds are p50 / p95 / max.

- Reports written: 64 of 64 finishes, 25.7 a minute
- Tasks: 448, 183.2 a minute from the first start to the last
- An answer waited for its score: 1080 / 3929 / 5232
- A report waited after the last score: 653 / 4066 / 4466
- Finish to report written: 8970 / 12822 / 14571
- Refused or failed: 3760 x yns-api 429, 1 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.2, 0.2
- Most requests at once: 40 in all, 20 in one instance
- Wait for a thread: 1 / 3 / 23. Most threads in use: 19.0
- Time in Gemini: 4210 / 4213 / 4362. Most calls at once: 40. Calls: 1928 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET /api/reports/{session_id} | 46 | 42 x 200, 4 x 404 | 58 / 83 / 85 |
| GET /api/reports/{session_id}/status | 61 | 61 x 200 | 63 / 76 / 82 |
| GET /api/sessions/ | 191 | 191 x 200 | 69 / 101 / 233 |
| GET /api/sessions/{session_id} | 81 | 81 x 200 | 64 / 82 / 96 |
| POST /api/sessions/ | 1928 | 1928 x 200 | 4322 / 4359 / 4580 |
| POST /api/sessions/{session_id}/finish | 64 | 64 x 200 | 280 / 403 / 554 |
| POST /api/sessions/{session_id}/turns | 452 | 452 x 200 | 76 / 103 / 181 |

## yns-worker

- Instances that got requests: 1, first at second 66.5
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 3 / 13. Most threads in use: 9.0
- Time in Gemini: 2520 / 3910 / 4120. Most calls at once: 10. Calls: 384 x evaluate_answer ok, 64 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 384 | 384 x 200 | 2805 / 4197 / 4465 |
| POST /tasks/write-report | 66 | 65 x 200, 1 x 503 | 2574 / 2756 / 2788 |

Database processor, one point a minute: 6%, 9%, 13%, 15%, 11%

## Instances started

None.
