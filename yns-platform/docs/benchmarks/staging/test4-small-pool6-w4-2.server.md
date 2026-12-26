# Server side: test4-small-pool6-w4-2

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 22.6 a minute
- Tasks: 630, 159.9 a minute from the first start to the last
- An answer waited for its score: 21984 / 99441 / 145903
- A report waited after the last score: 40174 / 203119 / 221285
- Finish to report written: 108517 / 232949 / 233616
- Refused or failed: 17 x yns-api 500, 296 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 80 in all, 80 in one instance
- Wait for a thread: 14 / 3580 / 8284. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 20 | 20 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 649 / 3782 / 8538 |
| GET /api/reports/{session_id}/status | 1068 | 1061 x 200, 7 x 500 | 445 / 7598 / 21680 |
| GET /api/sessions/ | 140 | 139 x 200, 1 x 500 | 313 / 5998 / 15466 |
| GET /api/sessions/{session_id} | 1065 | 1057 x 200, 8 x 500 | 437 / 7708 / 23740 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 1101 / 2292 / 2618 |
| POST /api/sessions/{session_id}/turns | 350 | 349 x 200, 1 x 500 | 493 / 9348 / 20065 |

## yns-worker

- Instances that got requests: 4, first at second 11.2, 11.2, 11.2, 11.7
- Most requests at once: 40 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 19. Most threads in use: 9.0
- Time in Gemini: 2545 / 3914 / 4095. Most calls at once: 40. Calls: 566 x evaluate_answer ok, 97 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 768 | 540 x 200, 228 x 503 | 2731 / 6751 / 10450 |
| POST /tasks/write-report | 160 | 92 x 200, 68 x 503 | 2602 / 7275 / 10221 |

Database processor, one point a minute: 14%, 26%, 25%, 14%, 9%, 22%

## Instances started

None.
