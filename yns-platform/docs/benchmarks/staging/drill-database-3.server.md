# Server side: drill-database-3

Milliseconds are p50 / p95 / max.

- Reports written: 20 of 20 finishes, 6.1 a minute. Those that the sweep queued again are not in this count
- Tasks: 140, 43.1 a minute from the first start to the last
- An answer waited for its score: 6057 / 9600 / 85538
- A report waited after the last score: 8179 / 162249 / 162563
- Finish to report written: 21146 / 176533 / 176963
- Refused or failed: 10 x yns-api 500, 28 x yns-worker 503
- Logged by the app: 7 x lease_replaced, 7 x scoring_postponed

## yns-api

- Instances that got requests: 1, first at second 2.9
- Most requests at once: 7 in all, 7 in one instance
- Wait for a thread: 1 / 4 / 30. Most threads in use: 6.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /api/sessions/{session_id}/finish | 20 | 20 x 200 | 317 / 415 / 466 |
| POST /api/sessions/{session_id}/turns | 450 | 440 x 200, 10 x 500 | 83 / 112 / 225 |

## yns-worker

- Instances that got requests: 1, first at second 3.2
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 2. Most threads in use: 9.0
- Time in Gemini: 2560 / 3863 / 4104. Most calls at once: 10. Calls: 121 x evaluate_answer ok, 26 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 123 | 120 x 200, 3 x 503 | 2926 / 4071 / 4349 |
| POST /tasks/sweep | 2 | 2 x 200 | 1173 / 1254 / 1254 |
| POST /tasks/write-report | 46 | 21 x 200, 25 x 503 | 2352 / 2697 / 2721 |

Database processor, one point a minute: 11%, 21%, 20%, 9%, 15%

## Instances started

None.
