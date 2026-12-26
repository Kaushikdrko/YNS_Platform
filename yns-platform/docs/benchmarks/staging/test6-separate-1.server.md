# Server side: test6-separate-1

Milliseconds are p50 / p95 / max.

- Reports written: 50 of 50 finishes, 16.7 a minute
- Tasks: 350, 118.7 a minute from the first start to the last
- An answer waited for its score: 85007 / 155693 / 164262
- A report waited after the last score: 179 / 209 / 1034
- Finish to report written: 93946 / 163801 / 169459
- Refused or failed: 1 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 17 in all, 14 in one instance
- Wait for a thread: 1 / 9 / 115. Most threads in use: 13.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 58 | 58 x 404 | 1 / 1 / 3 |
| GET /api/reports/{session_id} | 100 | 50 x 200, 50 x 404 | 64 / 154 / 304 |
| GET /api/reports/{session_id}/status | 670 | 670 x 200 | 63 / 130 / 325 |
| GET /api/sessions/ | 140 | 140 x 200 | 66 / 99 / 212 |
| GET /api/sessions/{session_id} | 670 | 670 x 200 | 65 / 132 / 427 |
| POST /api/sessions/{session_id}/finish | 50 | 50 x 200 | 359 / 597 / 771 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 72 / 115 / 406 |

## yns-worker

- Instances that got requests: 1, first at second 11.3
- Most requests at once: 8 in all, 8 in one instance
- Wait for a thread: 0 / 1 / 23. Most threads in use: 7.0
- Time in Gemini: 2533 / 3984 / 4093. Most calls at once: 7. Calls: 300 x evaluate_answer ok, 50 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 300 | 300 x 200 | 2845 / 4148 / 4358 |
| POST /tasks/write-report | 52 | 51 x 200, 1 x 503 | 2549 / 2737 / 2754 |

Database processor, one point a minute: 7%, 9%, 9%, 7%, 9%

## Instances started

None.
