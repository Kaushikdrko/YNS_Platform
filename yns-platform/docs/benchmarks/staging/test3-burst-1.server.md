# Server side: test3-burst-1

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 50.3 a minute
- Tasks: 630, 379.2 a minute from the first start to the last
- An answer waited for its score: 68042 / 86844 / 88637
- A report waited after the last score: 23752 / 61511 / 83425
- Finish to report written: 99545 / 101312 / 101662
- Refused or failed: 2 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.1
- Most requests at once: 63 in all, 54 in one instance
- Wait for a thread: 2 / 297 / 1089. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 20 | 20 x 404 | 1 / 5 / 7 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 83 / 1372 / 2209 |
| GET /api/reports/{session_id}/status | 1260 | 1260 x 200 | 70 / 975 / 2849 |
| GET /api/sessions/ | 140 | 140 x 200 | 76 / 985 / 2410 |
| GET /api/sessions/{session_id} | 1251 | 1251 x 200 | 71 / 753 / 2410 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 1375 / 3034 / 3318 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 81 / 1073 / 3195 |

## yns-worker

- Instances that got requests: 4, first at second 15.8, 52.9, 67.8, 69.0
- Most requests at once: 40 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 206. Most threads in use: 9.0
- Time in Gemini: 2542 / 3953 / 4106. Most calls at once: 40. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2908 / 4158 / 4493 |
| POST /tasks/write-report | 94 | 92 x 200, 2 x 503 | 2522 / 2712 / 2755 |

Database processor, one point a minute: 5%, 10%, 14%, 10%

## Instances started

- yns-worker at second 11.0, AUTOSCALING, ready after 4.7 s
- yns-worker at second 47.5, AUTOSCALING, ready after 5.4 s
- yns-worker at second 54.6, AUTOSCALING, ready after 13.2 s
- yns-worker at second 55.5, AUTOSCALING, ready after 13.4 s
