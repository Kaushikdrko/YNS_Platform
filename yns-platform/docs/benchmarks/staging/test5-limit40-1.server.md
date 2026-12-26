# Server side: test5-limit40-1

Milliseconds are p50 / p95 / max.

- Reports written: 180 of 180 finishes, 29.6 a minute
- Tasks: 1260, 209.1 a minute from the first start to the last
- An answer waited for its score: 80803 / 152374 / 160423
- A report waited after the last score: 85035 / 151346 / 159749
- Finish to report written: 198849 / 245062 / 249461
- Refused or failed: 2196 x yns-api 503, 4 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 78 in all, 40 in one instance
- Wait for a thread: 1 / 15 / 295. Most threads in use: 39.0
- Time in Gemini: 1011 / 5179 / 5423. Most calls at once: 67. Calls: 2196 x plan_session busy, 2004 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 3 | 3 x 404 | 1 / 2 / 2 |
| GET /api/reports/{session_id} | 360 | 180 x 200, 180 x 404 | 58 / 140 / 356 |
| GET /api/reports/{session_id}/status | 3871 | 3871 x 200 | 62 / 153 / 1083 |
| GET /api/sessions/ | 420 | 420 x 200 | 80 / 209 / 660 |
| GET /api/sessions/{session_id} | 3871 | 3871 x 200 | 65 / 154 / 834 |
| POST /api/sessions/ | 4200 | 2004 x 200, 2196 x 503 | 1186 / 5320 / 5901 |
| POST /api/sessions/{session_id}/finish | 180 | 180 x 200 | 281 / 547 / 1047 |
| POST /api/sessions/{session_id}/turns | 1050 | 1050 x 200 | 79 / 226 / 1106 |

## yns-worker

- Instances that got requests: 1, first at second 31.3
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 9. Most threads in use: 9.0
- Time in Gemini: 2558 / 3907 / 4231. Most calls at once: 10. Calls: 1080 x evaluate_answer ok, 180 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 1080 | 1080 x 200 | 2935 / 4162 / 4460 |
| POST /tasks/write-report | 188 | 184 x 200, 4 x 503 | 2583 / 2758 / 2789 |

Database processor, one point a minute: 10%, 18%, 28%, 27%, 20%, 13%, 11%, 9%

## Instances started

- yns-api at second 405.8, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
- yns-api at second 405.8, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
