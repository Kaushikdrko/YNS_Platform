# Server side: test4-small-pool15-w1-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 29.4 a minute
- Tasks: 630, 208.9 a minute from the first start to the last
- An answer waited for its score: 73755 / 141160 / 147472
- A report waited after the last score: 82951 / 141030 / 145410
- Finish to report written: 167367 / 172144 / 172513
- Refused or failed: 2 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.1
- Most requests at once: 43 in all, 43 in one instance
- Wait for a thread: 5 / 123 / 528. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 20 | 20 x 404 | 1 / 1 / 2 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 112 / 698 / 980 |
| GET /api/reports/{session_id}/status | 1806 | 1806 x 200 | 85 / 526 / 1191 |
| GET /api/sessions/ | 140 | 140 x 200 | 75 / 547 / 1092 |
| GET /api/sessions/{session_id} | 1806 | 1806 x 200 | 84 / 434 / 1253 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 938 / 1529 / 1778 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 80 / 724 / 1554 |

## yns-worker

- Instances that got requests: 1, first at second 11.1
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 11. Most threads in use: 9.0
- Time in Gemini: 2583 / 3985 / 4106. Most calls at once: 10. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2933 / 4173 / 4376 |
| POST /tasks/write-report | 93 | 91 x 200, 2 x 503 | 2550 / 2713 / 2750 |

Database processor, one point a minute: 13%, 24%, 31%, 27%, 15%

## Instances started

None.
