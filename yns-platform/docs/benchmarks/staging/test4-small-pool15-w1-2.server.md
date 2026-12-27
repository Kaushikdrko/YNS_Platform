# Server side: test4-small-pool15-w1-2

Milliseconds are p50 / p95 / max.

- Reports written: 89 of 90 finishes, 27.6 a minute
- Tasks: 629, 198.6 a minute from the first start to the last
- An answer waited for its score: 69519 / 135249 / 144962
- A report waited after the last score: 89271 / 139266 / 143366
- Finish to report written: 171133 / 181207 / 188160
- Refused or failed: 8 x yns-api 500, 8 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 70 in all, 70 in one instance
- Wait for a thread: 10 / 405 / 1478. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 19 | 19 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 179 | 87 x 200, 90 x 404, 2 x 500 | 656 / 1974 / 3196 |
| GET /api/reports/{session_id}/status | 1820 | 1817 x 200, 3 x 500 | 186 / 1505 / 2986 |
| GET /api/sessions/ | 140 | 140 x 200 | 110 / 1072 / 1782 |
| GET /api/sessions/{session_id} | 1820 | 1817 x 200, 3 x 500 | 195 / 1689 / 3255 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 1150 / 2360 / 3048 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 105 / 1434 / 2329 |

## yns-worker

- Instances that got requests: 1, first at second 10.8
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 13. Most threads in use: 9.0
- Time in Gemini: 2499 / 3951 / 4104. Most calls at once: 10. Calls: 540 x evaluate_answer ok, 91 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2804 / 4198 / 6054 |
| POST /tasks/write-report | 100 | 92 x 200, 8 x 503 | 3640 / 5235 / 5963 |

Database processor, one point a minute: 12%, 31%, 36%, 23%, 15%, 8%, 13%

## Instances started

None.
