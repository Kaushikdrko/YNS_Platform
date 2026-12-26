# Server side: test5-limit20-1

Milliseconds are p50 / p95 / max.

- Reports written: 56 of 56 finishes, 22.7 a minute
- Tasks: 392, 161.7 a minute from the first start to the last
- An answer waited for its score: 722 / 2849 / 4252
- A report waited after the last score: 236 / 2617 / 4141
- Finish to report written: 8486 / 11693 / 13404
- Refused or failed: 3712 x yns-api 429, 1 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 40 in all, 20 in one instance
- Wait for a thread: 1 / 9 / 72. Most threads in use: 19.0
- Time in Gemini: 4210 / 4218 / 4316. Most calls at once: 40. Calls: 1916 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 35 | 35 x 404 | 1 / 1 / 2 |
| GET /api/reports/{session_id} | 45 | 40 x 200, 5 x 404 | 61 / 113 / 180 |
| GET /api/reports/{session_id}/status | 51 | 51 x 200 | 68 / 101 / 178 |
| GET /api/sessions/ | 181 | 181 x 200 | 81 / 159 / 338 |
| GET /api/sessions/{session_id} | 58 | 58 x 200 | 74 / 92 / 178 |
| POST /api/sessions/ | 1916 | 1916 x 200 | 4333 / 4409 / 4769 |
| POST /api/sessions/{session_id}/finish | 56 | 56 x 200 | 282 / 503 / 659 |
| POST /api/sessions/{session_id}/turns | 451 | 451 x 200 | 87 / 156 / 446 |

## yns-worker

- Instances that got requests: 1, first at second 63.1
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 2 / 20. Most threads in use: 9.0
- Time in Gemini: 2547 / 4006 / 4107. Most calls at once: 10. Calls: 336 x evaluate_answer ok, 56 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 336 | 336 x 200 | 2942 / 4264 / 4488 |
| POST /tasks/write-report | 58 | 57 x 200, 1 x 503 | 2589 / 2767 / 2777 |

Database processor, one point a minute: 11%, 17%, 15%, 12%

## Instances started

- yns-api at second 221.7, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
- yns-api at second 221.7, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
