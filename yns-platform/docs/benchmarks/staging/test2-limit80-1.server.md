# Server side: test2-limit80-1

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 0 finishes, None a minute
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: 2604 x yns-api 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 72 in all, 40 in one instance
- Wait for a thread: 1 / 6 / 165. Most threads in use: 39.0
- Time in Gemini: 1004 / 5178 / 5394. Most calls at once: 68. Calls: 2604 x plan_session busy, 2396 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 58 | 58 x 404 | 1 / 1 / 1 |
| GET /api/sessions/ | 500 | 500 x 200 | 70 / 132 / 375 |
| POST /api/sessions/ | 5000 | 2396 x 200, 2604 x 503 | 1126 / 5290 / 5589 |
| POST /api/sessions/{session_id}/turns | 1250 | 1250 x 200 | 74 / 122 / 366 |

## yns-worker

- Instances that got requests: 0, first at second -
- Most requests at once: 0 in all, 0 in one instance
- Wait for a thread: -. Most threads in use: None
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |

Database processor, one point a minute: 11%, 14%, 16%, 17%, 15%

## Instances started

- yns-api at second 258.6, DEPLOYMENT_ROLLOUT, ready after None s
