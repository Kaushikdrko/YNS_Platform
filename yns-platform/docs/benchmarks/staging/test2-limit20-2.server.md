# Server side: test2-limit20-2

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 0 finishes, None a minute
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: none

## yns-api

- Instances that got requests: 8, first at second 0.0, 0.0, 0.0, 0.1, 10.0, 10.0, 10.3, 13.3
- Most requests at once: 111 in all, 20 in one instance
- Wait for a thread: 1 / 3 / 363. Most threads in use: 19.0
- Time in Gemini: 4210 / 4212 / 4369. Most calls at once: 108. Calls: 5000 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 47 | 47 x 404 | 1 / 3 / 12 |
| GET /api/sessions/ | 500 | 500 x 200 | 66 / 98 / 963 |
| POST /api/sessions/ | 5000 | 5000 x 200 | 4314 / 4350 / 5326 |
| POST /api/sessions/{session_id}/turns | 1250 | 1250 x 200 | 71 / 96 / 1099 |

## yns-worker

- Instances that got requests: 0, first at second -
- Most requests at once: 0 in all, 0 in one instance
- Wait for a thread: -. Most threads in use: None
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |

Database processor, one point a minute: 14%, 18%, 19%, 19%, 14%

## Instances started

- yns-api at second 4.9, AUTOSCALING, ready after 5.1 s
- yns-api at second 4.9, AUTOSCALING, ready after 5.7 s
- yns-api at second 4.9, AUTOSCALING, ready after 5.6 s
- yns-api at second 5.2, AUTOSCALING, ready after 5.1 s
- yns-api at second 5.2, AUTOSCALING, ready after 4.7 s
- yns-api at second 257.6, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 257.6, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 257.6, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 257.6, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 257.6, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 257.6, DEPLOYMENT_ROLLOUT, ready after None s
