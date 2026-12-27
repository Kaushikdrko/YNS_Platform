# Server side: drill-database-4

Milliseconds are p50 / p95 / max.

- Reports written: 15 of 20 finishes, 17.0 a minute. Those that the sweep queued again are not in this count
- Tasks: 134, 160.3 a minute from the first start to the last
- An answer waited for its score: 5682 / 9122 / 10095
- A report waited after the last score: 6251 / 11344 / 11344
- Finish to report written: 17435 / 26295 / 26295
- Refused or failed: 10 x yns-api 500, 21 x yns-worker 503
- Logged by the app: 5 x lease_replaced, 6 x scoring_postponed

## yns-api

- Instances that got requests: 1, first at second 2.4
- Most requests at once: 7 in all, 7 in one instance
- Wait for a thread: 1 / 3 / 14. Most threads in use: 6.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /api/sessions/{session_id}/finish | 20 | 20 x 200 | 319 / 386 / 416 |
| POST /api/sessions/{session_id}/turns | 415 | 405 x 200, 10 x 500 | 82 / 109 / 220 |

## yns-worker

- Instances that got requests: 1, first at second 2.7
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 2. Most threads in use: 9.0
- Time in Gemini: 2552 / 4015 / 4103. Most calls at once: 10. Calls: 120 x evaluate_answer ok, 25 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 121 | 120 x 200, 1 x 503 | 2828 / 4229 / 4352 |
| POST /tasks/sweep | 2 | 2 x 200 | 1255 / 1481 / 1481 |
| POST /tasks/write-report | 40 | 20 x 200, 20 x 503 | 2389 / 2714 / 2721 |

Database processor, one point a minute: 15%, 20%, 14%, 13%

## Instances started

None.
