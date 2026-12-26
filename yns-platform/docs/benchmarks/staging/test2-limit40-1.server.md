# Server side: test2-limit40-1

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 0 finishes, None a minute
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: 2660 x yns-api 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 2.8
- Most requests at once: 67 in all, 40 in one instance
- Wait for a thread: 1 / 7 / 178. Most threads in use: 39.0
- Time in Gemini: 1003 / 5183 / 5375. Most calls at once: 64. Calls: 2660 x plan_session busy, 2340 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 55 | 55 x 404 | 1 / 1 / 1 |
| GET /api/sessions/ | 500 | 500 x 200 | 70 / 119 / 1140 |
| POST /api/sessions/ | 5000 | 2340 x 200, 2660 x 503 | 1115 / 5302 / 5627 |
| POST /api/sessions/{session_id}/turns | 1250 | 1250 x 200 | 75 / 122 / 1047 |

## yns-worker

- Instances that got requests: 0, first at second -
- Most requests at once: 0 in all, 0 in one instance
- Wait for a thread: -. Most threads in use: None
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |

Database processor, one point a minute: 7%, 12%, 15%, 15%, 15%, 12%

## Instances started

- yns-api at second 258.8, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.8, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 260.6, DEPLOYMENT_ROLLOUT, ready after None s
