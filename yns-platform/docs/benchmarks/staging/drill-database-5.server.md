# Server side: drill-database-5

Milliseconds are p50 / p95 / max.

- Reports written: 20 of 20 finishes, 5.9 a minute. Those that the sweep queued again are not in this count
- Tasks: 140, 41.7 a minute from the first start to the last
- An answer waited for its score: 6568 / 10851 / 89954
- A report waited after the last score: 8728 / 169283 / 169516
- Finish to report written: 21846 / 183993 / 184462
- Refused or failed: 10 x yns-api 500, 34 x yns-worker 503
- Logged by the app: 9 x lease_replaced, 12 x scoring_postponed

## yns-api

- Instances that got requests: 1, first at second 1.9
- Most requests at once: 7 in all, 7 in one instance
- Wait for a thread: 1 / 4 / 19. Most threads in use: 6.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /api/sessions/{session_id}/finish | 20 | 20 x 200 | 316 / 418 / 434 |
| POST /api/sessions/{session_id}/turns | 470 | 460 x 200, 10 x 500 | 81 / 107 / 209 |

## yns-worker

- Instances that got requests: 1, first at second 2.2
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 3. Most threads in use: 9.0
- Time in Gemini: 2500 / 3982 / 4092. Most calls at once: 10. Calls: 125 x evaluate_answer ok, 23 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 135 | 120 x 200, 15 x 503 | 2621 / 4192 / 4311 |
| POST /tasks/sweep | 1 | 1 x 200 | 1348 / 1348 / 1348 |
| POST /tasks/write-report | 44 | 25 x 200, 19 x 503 | 2381 / 2652 / 2687 |

Database processor, one point a minute: 13%, 21%, 18%, 10%

## Instances started

None.
