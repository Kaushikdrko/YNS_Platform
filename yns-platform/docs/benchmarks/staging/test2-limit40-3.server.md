# Server side: test2-limit40-3

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 0 finishes, None a minute
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: 2304 x yns-api 503

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.0, 94.1
- Most requests at once: 85 in all, 40 in one instance
- Wait for a thread: 1 / 11 / 472. Most threads in use: 39.0
- Time in Gemini: 4280 / 5178 / 5875. Most calls at once: 82. Calls: 2304 x plan_session busy, 2696 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 35 | 35 x 404 | 1 / 1 / 2 |
| GET /api/sessions/ | 500 | 500 x 200 | 72 / 182 / 1298 |
| POST /api/sessions/ | 5000 | 2696 x 200, 2304 x 503 | 4511 / 5313 / 6546 |
| POST /api/sessions/{session_id}/turns | 1250 | 1250 x 200 | 75 / 188 / 1265 |

## yns-worker

- Instances that got requests: 0, first at second -
- Most requests at once: 0 in all, 0 in one instance
- Wait for a thread: -. Most threads in use: None
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |

Database processor, one point a minute: 12%, 15%, 21%, 23%, 17%

## Instances started

- yns-api at second 77.9, AUTOSCALING, ready after 16.2 s
- yns-api at second 258.0, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.0, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.0, DEPLOYMENT_ROLLOUT, ready after None s
