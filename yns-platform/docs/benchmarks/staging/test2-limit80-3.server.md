# Server side: test2-limit80-3

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 0 finishes, None a minute
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: 2538 x yns-api 503

## yns-api

- Instances that got requests: 6, first at second 0.0, 0.1, 0.1, 0.1, 0.2, 0.2
- Most requests at once: 91 in all, 40 in one instance
- Wait for a thread: 1 / 7 / 187. Most threads in use: 39.0
- Time in Gemini: 1012 / 5194 / 5423. Most calls at once: 87. Calls: 2538 x plan_session busy, 2462 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 15 | 15 x 404 | 1 / 1 / 1 |
| GET /api/sessions/ | 500 | 500 x 200 | 68 / 123 / 345 |
| POST /api/sessions/ | 5000 | 2462 x 200, 2538 x 503 | 1183 / 5308 / 5607 |
| POST /api/sessions/{session_id}/turns | 1250 | 1250 x 200 | 71 / 120 / 417 |

## yns-worker

- Instances that got requests: 0, first at second -
- Most requests at once: 0 in all, 0 in one instance
- Wait for a thread: -. Most threads in use: None
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |

Database processor, one point a minute: 11%, 15%, 17%, 17%, 15%

## Instances started

- yns-api at second 258.7, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.7, DEPLOYMENT_ROLLOUT, ready after None s
