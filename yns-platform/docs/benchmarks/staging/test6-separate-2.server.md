# Server side: test6-separate-2

Milliseconds are p50 / p95 / max.

- Reports written: 50 of 50 finishes, 16.1 a minute
- Tasks: 350, 114.3 a minute from the first start to the last
- An answer waited for its score: 80101 / 161174 / 170542
- A report waited after the last score: 175 / 213 / 244
- Finish to report written: 86380 / 171672 / 176362
- Refused or failed: none

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.1
- Most requests at once: 17 in all, 13 in one instance
- Wait for a thread: 1 / 8 / 68. Most threads in use: 12.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 38 | 38 x 404 | 1 / 2 / 4 |
| GET /api/reports/{session_id} | 100 | 50 x 200, 50 x 404 | 59 / 102 / 247 |
| GET /api/reports/{session_id}/status | 669 | 669 x 200 | 62 / 115 / 323 |
| GET /api/sessions/ | 140 | 140 x 200 | 64 / 100 / 219 |
| GET /api/sessions/{session_id} | 669 | 669 x 200 | 63 / 114 / 344 |
| POST /api/sessions/{session_id}/finish | 50 | 50 x 200 | 306 / 503 / 579 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 69 / 115 / 244 |

## yns-worker

- Instances that got requests: 1, first at second 11.0
- Most requests at once: 9 in all, 9 in one instance
- Wait for a thread: 0 / 1 / 10. Most threads in use: 8.0
- Time in Gemini: 2534 / 3952 / 4110. Most calls at once: 9. Calls: 300 x evaluate_answer ok, 50 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 300 | 300 x 200 | 2767 / 4193 / 4337 |
| POST /tasks/write-report | 50 | 50 x 200 | 2601 / 2748 / 2768 |

Database processor, one point a minute: 9%, 10%, 8%, 6%

## Instances started

None.
