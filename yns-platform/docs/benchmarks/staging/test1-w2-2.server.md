# Server side: test1-w2-2

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 59.3 a minute
- Tasks: 630, 427.5 a minute from the first start to the last
- An answer waited for its score: 32891 / 64289 / 67609
- A report waited after the last score: 38645 / 64972 / 67560
- Finish to report written: 80251 / 81066 / 81279
- Refused or failed: 5 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.0, 13.4
- Most requests at once: 29 in all, 17 in one instance
- Wait for a thread: 1 / 14 / 105. Most threads in use: 16.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 16 | 16 x 404 | 1 / 83 / 83 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 61 / 152 / 317 |
| GET /api/reports/{session_id}/status | 1062 | 1062 x 200 | 63 / 150 / 418 |
| GET /api/sessions/ | 140 | 140 x 200 | 67 / 145 / 303 |
| GET /api/sessions/{session_id} | 1062 | 1062 x 200 | 65 / 144 / 466 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 287 / 536 / 672 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 71 / 135 / 340 |

## yns-worker

- Instances that got requests: 2, first at second 11.1, 11.1
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 9. Most threads in use: 9.0
- Time in Gemini: 2567 / 3983 / 4106. Most calls at once: 20. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2887 / 4161 / 4330 |
| POST /tasks/write-report | 98 | 93 x 200, 5 x 503 | 2491 / 2714 / 2745 |

Database processor, one point a minute: 16%, 21%

## Instances started

None.
