# Server side: test2-limit20-1

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 0 finishes, None a minute
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: none

## yns-api

- Instances that got requests: 9, first at second 0.0, 0.0, 0.0, 9.2, 10.0, 12.8, 17.0, 17.0, 18.7
- Most requests at once: 124 in all, 20 in one instance
- Wait for a thread: 1 / 5 / 267. Most threads in use: 19.0
- Time in Gemini: 4210 / 4213 / 4406. Most calls at once: 119. Calls: 5000 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 54 | 54 x 404 | 1 / 2 / 3 |
| GET /api/sessions/ | 500 | 500 x 200 | 69 / 115 / 1325 |
| POST /api/sessions/ | 5000 | 5000 x 200 | 4316 / 4370 / 5841 |
| POST /api/sessions/{session_id}/turns | 1250 | 1250 x 200 | 74 / 122 / 1439 |

## yns-worker

- Instances that got requests: 0, first at second -
- Most requests at once: 0 in all, 0 in one instance
- Wait for a thread: -. Most threads in use: None
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |

Database processor, one point a minute: 12%, 17%, 24%, 20%, 17%, 12%

## Instances started

- yns-api at second 3.9, AUTOSCALING, ready after 13.0 s
- yns-api at second 3.9, AUTOSCALING, ready after 5.1 s
- yns-api at second 4.1, AUTOSCALING, ready after 5.8 s
- yns-api at second 6.5, AUTOSCALING, ready after 6.0 s
- yns-api at second 7.3, AUTOSCALING, ready after 9.6 s
- yns-api at second 9.6, AUTOSCALING, ready after 7.1 s
- yns-api at second 258.0, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.0, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.0, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.0, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.0, DEPLOYMENT_ROLLOUT, ready after None s
- yns-api at second 258.0, DEPLOYMENT_ROLLOUT, ready after None s
