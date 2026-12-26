# Server side: test1-w1-2

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 30.3 a minute
- Tasks: 630, 215.1 a minute from the first start to the last
- An answer waited for its score: 71786 / 137767 / 144392
- A report waited after the last score: 80892 / 139112 / 142679
- Finish to report written: 161951 / 168419 / 169186
- Refused or failed: none

## yns-api

- Instances that got requests: 2, first at second 0.1, 0.3
- Most requests at once: 58 in all, 48 in one instance
- Wait for a thread: 1 / 72 / 594. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 23 | 23 x 404 | 1 / 1 / 2 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 62 / 815 / 1572 |
| GET /api/reports/{session_id}/status | 1809 | 1809 x 200 | 63 / 341 / 1747 |
| GET /api/sessions/ | 140 | 140 x 200 | 67 / 231 / 1427 |
| GET /api/sessions/{session_id} | 1809 | 1809 x 200 | 65 / 308 / 1853 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 527 / 1810 / 2482 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 74 / 625 / 1698 |

## yns-worker

- Instances that got requests: 1, first at second 11.1
- Most requests at once: 10 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 13. Most threads in use: 9.0
- Time in Gemini: 2533 / 3952 / 4107. Most calls at once: 10. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2874 / 4144 / 4375 |
| POST /tasks/write-report | 90 | 90 x 200 | 2526 / 2760 / 2862 |

Database processor, one point a minute: 14%, 15%, 13%, 17%

## Instances started

None.
