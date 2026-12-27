# Server side: test2-limit40-2

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 0 finishes, None a minute
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: 2607 x yns-api 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 69 in all, 40 in one instance
- Wait for a thread: 1 / 5 / 246. Most threads in use: 39.0
- Time in Gemini: 1003 / 5181 / 5305. Most calls at once: 66. Calls: 2607 x plan_session busy, 2393 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 52 | 52 x 404 | 1 / 1 / 2 |
| GET /api/sessions/ | 500 | 500 x 200 | 69 / 125 / 549 |
| POST /api/sessions/ | 5000 | 2393 x 200, 2607 x 503 | 1126 / 5308 / 5524 |
| POST /api/sessions/{session_id}/turns | 1250 | 1250 x 200 | 75 / 120 / 567 |

## yns-worker

- Instances that got requests: 0, first at second -
- Most requests at once: 0 in all, 0 in one instance
- Wait for a thread: -. Most threads in use: None
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |

Database processor, one point a minute: 12%, 18%, 19%, 22%, 19%

## Instances started

- yns-api at second 258.7, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.7, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 259.5, DEPLOYMENT_ROLLOUT, ready after None s
