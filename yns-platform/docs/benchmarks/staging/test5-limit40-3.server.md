# Server side: test5-limit40-3

Milliseconds are p50 / p95 / max.

- Reports written: 180 of 180 finishes, 29.2 a minute
- Tasks: 1260, 206.1 a minute from the first start to the last
- An answer waited for its score: 81062 / 152412 / 162151
- A report waited after the last score: 86348 / 153900 / 161553
- Finish to report written: 198135 / 247647 / 253324
- Refused or failed: 2172 x yns-api 503, 6 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 2.1
- Most requests at once: 76 in all, 40 in one instance
- Wait for a thread: 1 / 17 / 312. Most threads in use: 39.0
- Time in Gemini: 1011 / 5143 / 5333. Most calls at once: 70. Calls: 2172 x plan_session busy, 2028 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 9 | 9 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 360 | 180 x 200, 180 x 404 | 59 / 157 / 392 |
| GET /api/reports/{session_id}/status | 3616 | 3616 x 200 | 65 / 184 / 786 |
| GET /api/sessions/ | 420 | 420 x 200 | 81 / 216 / 1390 |
| GET /api/sessions/{session_id} | 3590 | 3590 x 200 | 67 / 182 / 641 |
| POST /api/sessions/ | 4200 | 2028 x 200, 2172 x 503 | 1205 / 5293 / 5840 |
| POST /api/sessions/{session_id}/finish | 180 | 180 x 200 | 285 / 535 / 856 |
| POST /api/sessions/{session_id}/turns | 1050 | 1050 x 200 | 85 / 227 / 1254 |

## yns-worker

- Instances that got requests: 1, first at second 30.6
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 13. Most threads in use: 9.0
- Time in Gemini: 2568 / 3963 / 4107. Most calls at once: 10. Calls: 1080 x evaluate_answer ok, 180 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 1080 | 1080 x 200 | 2919 / 4205 / 4401 |
| POST /tasks/write-report | 192 | 186 x 200, 6 x 503 | 2579 / 2774 / 2838 |

Database processor, one point a minute: 14%, 15%, 24%, 30%, 29%, 18%, 12%, 10%

## Instances started

- yns-api at second 410.9, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
- yns-api at second 410.9, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
