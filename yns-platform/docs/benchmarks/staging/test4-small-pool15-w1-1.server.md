# Server side: test4-small-pool15-w1-1

Milliseconds are p50 / p95 / max.

- Reports written: 86 of 90 finishes, 16.4 a minute
- Tasks: 626, 120.5 a minute from the first start to the last
- An answer waited for its score: 103251 / 226184 / 303742
- A report waited after the last score: 107259 / 204154 / 246806
- Finish to report written: 243315 / 272104 / 310159
- Refused or failed: 62 x yns-api 500, 66 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 80 in all, 80 in one instance
- Wait for a thread: 23 / 1990 / 4714. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 4 | 4 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 175 | 81 x 200, 90 x 404, 4 x 500 | 686 / 1469 / 3698 |
| GET /api/reports/{session_id}/status | 2204 | 2180 x 200, 24 x 500 | 1098 / 4184 / 9017 |
| GET /api/sessions/ | 140 | 140 x 200 | 994 / 4154 / 5403 |
| GET /api/sessions/{session_id} | 2204 | 2170 x 200, 34 x 500 | 1164 / 4222 / 10189 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 1328 / 2501 / 2662 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 1229 / 5483 / 7601 |

## yns-worker

- Instances that got requests: 1, first at second 10.6
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 2 / 232. Most threads in use: 9.0
- Time in Gemini: 2557 / 3965 / 4107. Most calls at once: 10. Calls: 565 x evaluate_answer ok, 93 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 580 | 540 x 200, 40 x 503 | 3981 / 6055 / 9512 |
| POST /tasks/write-report | 118 | 93 x 200, 25 x 503 | 3714 / 5461 / 6725 |

Database processor, one point a minute: 20%, 26%, 20%, 19%, 19%, 13%

## Instances started

None.
