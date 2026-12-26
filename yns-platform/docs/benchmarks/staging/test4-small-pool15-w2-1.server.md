# Server side: test4-small-pool15-w2-1

Milliseconds are p50 / p95 / max.

- Reports written: 89 of 89 finishes, 20.8 a minute
- Tasks: 623, 146.9 a minute from the first start to the last
- An answer waited for its score: 37881 / 145282 / 218001
- A report waited after the last score: 62482 / 212747 / 217461
- Finish to report written: 168364 / 237967 / 252251
- Refused or failed: 628 x yns-api 500, 161 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 69 in all, 69 in one instance
- Wait for a thread: 17 / 916 / 3128. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 22 | 22 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 178 | 75 x 200, 87 x 404, 16 x 500 | 865 / 3740 / 8315 |
| GET /api/reports/{session_id}/status | 1549 | 1267 x 200, 282 x 500 | 912 / 3996 / 12956 |
| GET /api/sessions/ | 140 | 132 x 200, 8 x 500 | 171 / 1341 / 2200 |
| GET /api/sessions/{session_id} | 1548 | 1246 x 200, 302 x 500 | 904 / 4229 / 13489 |
| POST /api/sessions/{session_id}/finish | 90 | 89 x 200, 1 x 500 | 1706 / 2642 / 3072 |
| POST /api/sessions/{session_id}/turns | 350 | 331 x 200, 19 x 500 | 145 / 1542 / 2699 |

## yns-worker

- Instances that got requests: 2, first at second 10.8, 21.6
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 36. Most threads in use: 9.0
- Time in Gemini: 2526 / 3973 / 4105. Most calls at once: 20. Calls: 584 x evaluate_answer ok, 104 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 650 | 534 x 200, 116 x 503 | 3338 / 6602 / 9222 |
| POST /tasks/write-report | 137 | 92 x 200, 45 x 503 | 3903 / 7511 / 9035 |

Database processor, one point a minute: 20%, 32%, 28%, 23%, 17%, 21%

## Instances started

- yns-worker at second 11.2, AUTOSCALING, ready after 10.3 s
