# Server side: test2-limit20-3

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 0 finishes, None a minute
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: none

## yns-api

- Instances that got requests: 6, first at second 0.0, 0.0, 0.0, 0.1, 0.3, 116.8
- Most requests at once: 94 in all, 20 in one instance
- Wait for a thread: 1 / 2 / 121. Most threads in use: 19.0
- Time in Gemini: 4210 / 4211 / 4387. Most calls at once: 90. Calls: 5000 x plan_session ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 7 | 7 x 404 | 1 / 1 / 1 |
| GET /api/sessions/ | 500 | 500 x 200 | 64 / 88 / 309 |
| POST /api/sessions/ | 5000 | 5000 x 200 | 4311 / 4338 / 5007 |
| POST /api/sessions/{session_id}/turns | 1250 | 1250 x 200 | 69 / 94 / 837 |

## yns-worker

- Instances that got requests: 0, first at second -
- Most requests at once: 0 in all, 0 in one instance
- Wait for a thread: -. Most threads in use: None
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |

Database processor, one point a minute: 12%, 15%, 18%, 18%, 15%

## Instances started

- yns-api at second 28.6, AUTOSCALING, ready after 5.1 s
