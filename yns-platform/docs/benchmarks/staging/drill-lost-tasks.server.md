# Server side: drill-lost-tasks

Milliseconds are p50 / p95 / max.

- Reports written: 0 of 40 finishes, None a minute. Those that the sweep queued again are not in this count
- Tasks: 0, None a minute from the first start to the last
- An answer waited for its score: -
- A report waited after the last score: -
- Finish to report written: -
- Refused or failed: none
- Logged by the app: nothing unusual

## yns-api

- Instances that got requests: 1, first at second 123.9
- Most requests at once: 40 in all, 40 in one instance
- Wait for a thread: 59 / 207 / 222. Most threads in use: 38.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /api/sessions/{session_id}/finish | 40 | 40 x 200 | 1408 / 2064 / 2210 |

## yns-worker

- Instances that got requests: 1, first at second 329.9
- Most requests at once: 5 in all, 5 in one instance
- Wait for a thread: 0 / 1 / 4. Most threads in use: 4.0
- Time in Gemini: 2432 / 3676 / 4038. Most calls at once: 5. Calls: 20 x evaluate_answer ok, 40 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 20 | 20 x 200 | 3097 / 4098 / 4184 |
| POST /tasks/sweep | 2 | 2 x 200 | 1463 / 3054 / 3054 |
| POST /tasks/write-report | 40 | 40 x 200 | 2496 / 2707 / 2712 |

Database processor, one point a minute: 9%, 8%, 8%, 8%, 7%, 7%, 9%, 9%, 8%

## Instances started

None.
