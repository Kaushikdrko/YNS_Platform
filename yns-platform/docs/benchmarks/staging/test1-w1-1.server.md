# Server side: test1-w1-1

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 26.3 a minute
- Tasks: 630, 186.6 a minute from the first start to the last
- An answer waited for its score: 94634 / 162850 / 170006
- A report waited after the last score: 85164 / 143821 / 159184
- Finish to report written: 188847 / 195037 / 195397
- Refused or failed: 1 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.1
- Most requests at once: 77 in all, 50 in one instance
- Wait for a thread: 1 / 174 / 706. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 35 | 35 x 404 | 1 / 1 / 2 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 74 / 957 / 1397 |
| GET /api/reports/{session_id}/status | 2044 | 2044 x 200 | 64 / 733 / 1746 |
| GET /api/sessions/ | 140 | 140 x 200 | 70 / 626 / 1109 |
| GET /api/sessions/{session_id} | 2044 | 2044 x 200 | 66 / 491 / 1671 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 778 / 1848 / 2119 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 80 / 619 / 1570 |

## yns-worker

- Instances that got requests: 1, first at second 11.5
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 14. Most threads in use: 9.0
- Time in Gemini: 2557 / 3897 / 4095. Most calls at once: 10. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2877 / 4137 / 4366 |
| POST /tasks/write-report | 92 | 91 x 200, 1 x 503 | 2575 / 2728 / 2744 |

Database processor, one point a minute: 10%, 14%, 17%, 16%, 14%

## Instances started

None.
