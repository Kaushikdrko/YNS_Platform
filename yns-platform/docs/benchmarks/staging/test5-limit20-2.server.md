# Server side: test5-limit20-2

Milliseconds are p50 / p95 / max.

- Reports written: 60 of 60 finishes, 23.8 a minute
- Tasks: 420, 169.6 a minute from the first start to the last
- An answer waited for its score: 683 / 2795 / 4874
- A report waited after the last score: 216 / 2743 / 3243
- Finish to report written: 8205 / 11435 / 12568
- Refused or failed: 3760 x yns-api 429, 3 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.1
- Most requests at once: 40 in all, 20 in one instance
- Wait for a thread: 1 / 7 / 72. Most threads in use: 19.0
- Time in Gemini: 4210 / 4216 / 4300. Most calls at once: 40. Calls: 1923 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 61 | 61 x 404 | 1 / 1 / 3 |
| GET /api/reports/{session_id} | 50 | 44 x 200, 6 x 404 | 63 / 98 / 113 |
| GET /api/reports/{session_id}/status | 64 | 64 x 200 | 66 / 104 / 117 |
| GET /api/sessions/ | 187 | 187 x 200 | 78 / 152 / 244 |
| GET /api/sessions/{session_id} | 84 | 84 x 200 | 75 / 129 / 161 |
| POST /api/sessions/ | 1923 | 1923 x 200 | 4334 / 4416 / 4630 |
| POST /api/sessions/{session_id}/finish | 60 | 60 x 200 | 266 / 383 / 489 |
| POST /api/sessions/{session_id}/turns | 454 | 454 x 200 | 87 / 162 / 355 |

## yns-worker

- Instances that got requests: 1, first at second 68.0
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 3 / 30. Most threads in use: 9.0
- Time in Gemini: 2585 / 3994 / 4106. Most calls at once: 10. Calls: 360 x evaluate_answer ok, 60 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 360 | 360 x 200 | 2918 / 4236 / 4563 |
| POST /tasks/write-report | 66 | 63 x 200, 3 x 503 | 2611 / 2763 / 2793 |

Database processor, one point a minute: 9%, 13%, 20%, 22%, 14%

## Instances started

- yns-api at second 226.3, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
- yns-api at second 226.3, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
