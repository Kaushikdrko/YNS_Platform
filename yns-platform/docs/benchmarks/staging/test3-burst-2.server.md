# Server side: test3-burst-2

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 45.0 a minute
- Tasks: 630, 360.8 a minute from the first start to the last
- An answer waited for its score: 79426 / 98847 / 101171
- A report waited after the last score: 25668 / 66022 / 93641
- Finish to report written: 111738 / 113388 / 113895
- Refused or failed: 4 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.1
- Most requests at once: 48 in all, 38 in one instance
- Wait for a thread: 2 / 72 / 396. Most threads in use: 37.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 6 | 6 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 70 / 485 / 704 |
| GET /api/reports/{session_id}/status | 1361 | 1361 x 200 | 68 / 408 / 1163 |
| GET /api/sessions/ | 140 | 140 x 200 | 74 / 233 / 924 |
| GET /api/sessions/{session_id} | 1361 | 1361 x 200 | 68 / 319 / 940 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 490 / 1199 / 1388 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 76 / 322 / 960 |

## yns-worker

- Instances that got requests: 4, first at second 23.3, 59.3, 71.8, 102.1
- Most requests at once: 39 in all, 10 in one instance
- Wait for a thread: 0 / 2 / 96. Most threads in use: 9.0
- Time in Gemini: 2458 / 3896 / 4093. Most calls at once: 39. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2714 / 4073 / 4968 |
| POST /tasks/write-report | 97 | 93 x 200, 4 x 503 | 2567 / 2744 / 2870 |

Database processor, one point a minute: 7%, 11%, 12%

## Instances started

- yns-worker at second 10.7, AUTOSCALING, ready after 12.6 s
- yns-worker at second 26.6, AUTOSCALING, ready after 5.0 s
- yns-worker at second 52.4, AUTOSCALING, ready after 6.4 s
- yns-worker at second 59.9, AUTOSCALING, ready after 11.9 s
