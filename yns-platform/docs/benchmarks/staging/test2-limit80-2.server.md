# Server side: test2-limit80-2

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 0 finishes, None a minute
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: 2031 x yns-api 503

## yns-api

- Instances that got requests: 6, first at second 0.0, 0.0, 0.0, 0.0, 0.1, 0.1
- Most requests at once: 92 in all, 41 in one instance
- Wait for a thread: 1 / 4 / 317. Most threads in use: 40.0
- Time in Gemini: 4210 / 5193 / 5345. Most calls at once: 89. Calls: 2031 x plan_session busy, 2969 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 17 | 17 x 404 | 1 / 3 / 3 |
| GET /api/sessions/ | 500 | 500 x 200 | 65 / 100 / 387 |
| POST /api/sessions/ | 5000 | 2969 x 200, 2031 x 503 | 4314 / 5299 / 5946 |
| POST /api/sessions/{session_id}/turns | 1250 | 1250 x 200 | 70 / 105 / 918 |

## yns-worker

- Instances that got requests: 0, first at second -
- Most requests at once: 0 in all, 0 in one instance
- Wait for a thread: -. Most threads in use: None
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |

Database processor, one point a minute: 12%, 13%, 16%, 16%, 16%, 11%

## Instances started

- yns-api at second 258.2, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.2, DEPLOYMENT_ROLLOUT, ready after None s
