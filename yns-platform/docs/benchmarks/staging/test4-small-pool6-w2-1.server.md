# Server side: test4-small-pool6-w2-1

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 40.1 a minute
- Tasks: 630, 286.3 a minute from the first start to the last
- An answer waited for its score: 76229 / 106552 / 110096
- A report waited after the last score: 42247 / 90679 / 109133
- Finish to report written: 123971 / 125089 / 128112
- Refused or failed: 3 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 70 in all, 70 in one instance
- Wait for a thread: 11 / 506 / 950. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 1 | 1 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 237 / 1777 / 2740 |
| GET /api/reports/{session_id}/status | 1435 | 1435 x 200 | 157 / 1257 / 2979 |
| GET /api/sessions/ | 140 | 140 x 200 | 125 / 1156 / 1928 |
| GET /api/sessions/{session_id} | 1435 | 1435 x 200 | 150 / 1005 / 3160 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 1301 / 2672 / 3328 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 125 / 1555 / 2856 |

## yns-worker

- Instances that got requests: 2, first at second 10.4, 10.4
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 6. Most threads in use: 9.0
- Time in Gemini: 2509 / 3963 / 4105. Most calls at once: 20. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2848 / 4183 / 4374 |
| POST /tasks/write-report | 95 | 92 x 200, 3 x 503 | 2526 / 2762 / 2770 |

Database processor, one point a minute: 14%, 28%, 32%

## Instances started

None.
