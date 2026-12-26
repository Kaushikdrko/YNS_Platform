# Server side: test7-zero-3

Milliseconds are p50 / p95 / max.

- Reports written: 1 of 1 finishes, 4.6 a minute
- Tasks: 7, 77.1 a minute from the first start to the last
- An answer waited for its score: 5899 / 6153 / 6153
- A report waited after the last score: 297 / 297 / 297
- Finish to report written: 13138 / 13138 / 13138
- Refused or failed: none

## yns-api

- Instances that got requests: 1, first at second 16.6
- Most requests at once: 2 in all, 2 in one instance
- Wait for a thread: 1 / 3 / 3. Most threads in use: 1.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET /api/reports/{session_id} | 2 | 1 x 200, 1 x 404 | 75 / 87 / 87 |
| GET /api/reports/{session_id}/status | 5 | 5 x 200 | 85 / 121 / 121 |
| GET /api/sessions/{session_id} | 5 | 5 x 200 | 87 / 97 / 97 |
| POST /api/sessions/{session_id}/finish | 1 | 1 x 200 | 915 / 915 / 915 |

## yns-worker

- Instances that got requests: 1, first at second 22.4
- Most requests at once: 6 in all, 6 in one instance
- Wait for a thread: 12 / 252 / 252. Most threads in use: 5.0
- Time in Gemini: 3073 / 3745 / 3745. Most calls at once: 6. Calls: 6 x evaluate_answer ok, 1 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 6 | 6 x 200 | 3726 / 4602 / 4602 |
| POST /tasks/write-report | 1 | 1 x 200 | 2605 / 2605 / 2605 |

Database processor, one point a minute: 5%, 5%

## Instances started

- yns-api at second 1.0, AUTOSCALING, ready after 15.5 s
- yns-worker at second 17.5, AUTOSCALING, ready after 4.9 s
