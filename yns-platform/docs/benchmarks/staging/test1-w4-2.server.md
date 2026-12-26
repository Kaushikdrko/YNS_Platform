# Server side: test1-w4-2

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 112.4 a minute
- Tasks: 630, 834.6 a minute from the first start to the last
- An answer waited for its score: 14086 / 28860 / 30708
- A report waited after the last score: 16895 / 28750 / 30148
- Finish to report written: 39405 / 41067 / 41203
- Refused or failed: 3 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.2, 13.5
- Most requests at once: 27 in all, 11 in one instance
- Wait for a thread: 1 / 16 / 102. Most threads in use: 10.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 25 | 25 x 404 | 1 / 2 / 2 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 65 / 168 / 351 |
| GET /api/reports/{session_id}/status | 707 | 707 x 200 | 71 / 156 / 427 |
| GET /api/sessions/ | 140 | 140 x 200 | 67 / 144 / 425 |
| GET /api/sessions/{session_id} | 707 | 707 x 200 | 72 / 161 / 420 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 304 / 502 / 607 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 74 / 135 / 343 |

## yns-worker

- Instances that got requests: 4, first at second 11.2, 11.2, 11.2, 11.2
- Most requests at once: 40 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 14. Most threads in use: 9.0
- Time in Gemini: 2534 / 3942 / 4114. Most calls at once: 40. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2851 / 4182 / 4408 |
| POST /tasks/write-report | 96 | 93 x 200, 3 x 503 | 2515 / 2750 / 2861 |

Database processor, one point a minute: 26%, 23%

## Instances started

None.
