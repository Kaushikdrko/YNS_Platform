# Server side: test5-limit40-2

Milliseconds are p50 / p95 / max.

- Reports written: 180 of 180 finishes, 29.6 a minute
- Tasks: 1260, 208.5 a minute from the first start to the last
- An answer waited for its score: 81124 / 150133 / 157856
- A report waited after the last score: 86577 / 150730 / 157632
- Finish to report written: 197033 / 243737 / 249258
- Refused or failed: 2201 x yns-api 503, 6 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 2.1
- Most requests at once: 79 in all, 40 in one instance
- Wait for a thread: 1 / 15 / 225. Most threads in use: 39.0
- Time in Gemini: 1008 / 5185 / 5383. Most calls at once: 66. Calls: 2201 x plan_session busy, 1999 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 10 | 10 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 360 | 180 x 200, 180 x 404 | 60 / 154 / 541 |
| GET /api/reports/{session_id}/status | 3809 | 3809 x 200 | 67 / 172 / 820 |
| GET /api/sessions/ | 420 | 420 x 200 | 81 / 199 / 917 |
| GET /api/sessions/{session_id} | 3805 | 3805 x 200 | 70 / 185 / 771 |
| POST /api/sessions/ | 4200 | 1999 x 200, 2201 x 503 | 1193 / 5324 / 6066 |
| POST /api/sessions/{session_id}/finish | 180 | 180 x 200 | 306 / 477 / 937 |
| POST /api/sessions/{session_id}/turns | 1050 | 1050 x 200 | 82 / 200 / 922 |

## yns-worker

- Instances that got requests: 1, first at second 30.5
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 11. Most threads in use: 9.0
- Time in Gemini: 2561 / 3951 / 4110. Most calls at once: 10. Calls: 1080 x evaluate_answer ok, 180 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 1080 | 1080 x 200 | 2899 / 4192 / 4404 |
| POST /tasks/write-report | 192 | 186 x 200, 6 x 503 | 2577 / 2778 / 2846 |

Database processor, one point a minute: 9%, 15%, 29%, 34%, 26%, 17%, 13%, 10%

## Instances started

- yns-api at second 408.1, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
- yns-api at second 408.1, MANUAL_OR_CUSTOMER_MIN_INSTANCE, ready after None s
