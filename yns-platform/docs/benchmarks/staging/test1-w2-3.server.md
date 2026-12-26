# Server side: test1-w2-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 59.6 a minute
- Tasks: 630, 429.1 a minute from the first start to the last
- An answer waited for its score: 33515 / 64311 / 67843
- A report waited after the last score: 37771 / 65292 / 67393
- Finish to report written: 79623 / 80670 / 81490
- Refused or failed: 2 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.2, 0.3, 12.9
- Most requests at once: 27 in all, 19 in one instance
- Wait for a thread: 1 / 25 / 324. Most threads in use: 18.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 1 | 1 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 63 / 187 / 378 |
| GET /api/reports/{session_id}/status | 1064 | 1064 x 200 | 64 / 216 / 905 |
| GET /api/sessions/ | 140 | 140 x 200 | 64 / 291 / 884 |
| GET /api/sessions/{session_id} | 1064 | 1064 x 200 | 65 / 187 / 827 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 301 / 666 / 726 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 69 / 227 / 925 |

## yns-worker

- Instances that got requests: 2, first at second 10.5, 10.6
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 6. Most threads in use: 9.0
- Time in Gemini: 2546 / 3862 / 4106. Most calls at once: 20. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2845 / 4084 / 4360 |
| POST /tasks/write-report | 93 | 91 x 200, 2 x 503 | 2516 / 2721 / 2838 |

Database processor, one point a minute: 20%, 16%

## Instances started

None.
