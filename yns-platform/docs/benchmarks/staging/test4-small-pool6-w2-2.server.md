# Server side: test4-small-pool6-w2-2

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 37.8 a minute
- Tasks: 630, 272.8 a minute from the first start to the last
- An answer waited for its score: 41390 / 95516 / 102112
- A report waited after the last score: 61025 / 100296 / 102303
- Finish to report written: 124256 / 125935 / 126347
- Refused or failed: 14 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.1
- Most requests at once: 80 in all, 80 in one instance
- Wait for a thread: 449 / 4193 / 5443. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 200 / 5727 / 12512 |
| GET /api/reports/{session_id}/status | 715 | 715 x 200 | 3454 / 9234 / 20746 |
| GET /api/sessions/ | 140 | 140 x 200 | 1258 / 7525 / 16124 |
| GET /api/sessions/{session_id} | 686 | 686 x 200 | 3741 / 10486 / 17686 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 274 / 583 / 919 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 1513 / 9765 / 15255 |

## yns-worker

- Instances that got requests: 2, first at second 10.3, 10.3
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 11. Most threads in use: 9.0
- Time in Gemini: 2534 / 3954 / 4108. Most calls at once: 20. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 4265 / 6716 / 8555 |
| POST /tasks/write-report | 118 | 104 x 200, 14 x 503 | 4228 / 5712 / 7225 |

Database processor, one point a minute: 29%, 25%, 22%

## Instances started

None.
