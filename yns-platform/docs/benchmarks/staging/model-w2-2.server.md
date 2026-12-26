# Server side: model-w2-2

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 142.2 a minute
- Tasks: 180, 306.6 a minute from the first start to the last
- An answer waited for its score: 5899 / 13061 / 14008
- A report waited after the last score: 10198 / 13165 / 13512
- Finish to report written: 23975 / 27757 / 28186
- Refused or failed: none

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.2, 13.1
- Most requests at once: 25 in all, 10 in one instance
- Wait for a thread: 1 / 12 / 192. Most threads in use: 9.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 35 | 35 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 60 / 135 / 356 |
| GET /api/reports/{session_id}/status | 583 | 583 x 200 | 69 / 175 / 347 |
| GET /api/sessions/ | 140 | 140 x 200 | 63 / 130 / 161 |
| GET /api/sessions/{session_id} | 583 | 583 x 200 | 68 / 172 / 573 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 228 / 414 / 533 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 67 / 124 / 319 |

## yns-worker

- Instances that got requests: 2, first at second 10.9, 11.1
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 2. Most threads in use: 9.0
- Time in Gemini: 2478 / 3863 / 4105. Most calls at once: 18. Calls: 90 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 90 | 90 x 200 | 3157 / 4308 / 4347 |
| POST /tasks/write-report | 90 | 90 x 200 | 2571 / 2763 / 2847 |

Database processor, one point a minute: 11%, 12%, 14%

## Instances started

None.
