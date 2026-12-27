# Server side: drill-database-2

Milliseconds are p50 / p95 / max.

- Reports written: 20 of 20 finishes, 6.2 a minute. Those that the sweep queued again are not in this count
- Tasks: 140, 43.9 a minute from the first start to the last
- An answer waited for its score: 4373 / 8101 / 83385
- A report waited after the last score: 4426 / 8380 / 154504
- Finish to report written: 16621 / 89823 / 167812
- Refused or failed: 10 x yns-api 500, 7 x yns-worker 503
- Logged by the app: 2 x lease_replaced, 2 x scoring_postponed

## yns-api

- Instances that got requests: 1, first at second 2.6
- Most requests at once: 7 in all, 7 in one instance
- Wait for a thread: 1 / 4 / 15. Most threads in use: 6.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /api/sessions/{session_id}/finish | 20 | 20 x 200 | 300 / 421 / 462 |
| POST /api/sessions/{session_id}/turns | 445 | 435 x 200, 10 x 500 | 82 / 121 / 234 |

## yns-worker

- Instances that got requests: 1, first at second 2.9
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 9. Most threads in use: 9.0
- Time in Gemini: 2488 / 3941 / 4083. Most calls at once: 10. Calls: 121 x evaluate_answer ok, 21 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 123 | 120 x 200, 3 x 503 | 2655 / 4141 / 4372 |
| POST /tasks/sweep | 1 | 1 x 200 | 1226 / 1226 / 1226 |
| POST /tasks/write-report | 24 | 20 x 200, 4 x 503 | 2464 / 2701 / 2705 |

Database processor, one point a minute: 19%, 21%, 19%, 11%

## Instances started

None.
