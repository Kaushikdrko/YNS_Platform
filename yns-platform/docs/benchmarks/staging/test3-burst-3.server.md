# Server side: test3-burst-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 46.1 a minute
- Tasks: 630, 346.2 a minute from the first start to the last
- An answer waited for its score: 77752 / 96410 / 98108
- A report waited after the last score: 24847 / 69130 / 96403
- Finish to report written: 109047 / 110663 / 111188
- Refused or failed: 5 x yns-worker 503

## yns-api

- Instances that got requests: 2, first at second 0.0, 0.0
- Most requests at once: 29 in all, 19 in one instance
- Wait for a thread: 1 / 20 / 203. Most threads in use: 18.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 50 | 50 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 78 / 222 / 346 |
| GET /api/reports/{session_id}/status | 1350 | 1350 x 200 | 66 / 186 / 508 |
| GET /api/sessions/ | 140 | 140 x 200 | 70 / 172 / 331 |
| GET /api/sessions/{session_id} | 1350 | 1350 x 200 | 68 / 178 / 527 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 333 / 678 / 853 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 73 / 148 / 500 |

## yns-worker

- Instances that got requests: 4, first at second 16.2, 62.6, 73.6, 92.1
- Most requests at once: 39 in all, 10 in one instance
- Wait for a thread: 0 / 3 / 254. Most threads in use: 9.0
- Time in Gemini: 2517 / 3940 / 4094. Most calls at once: 39. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2787 / 4183 / 4606 |
| POST /tasks/write-report | 100 | 95 x 200, 5 x 503 | 2577 / 3100 / 3308 |

Database processor, one point a minute: 4%, 8%, 13%, 16%

## Instances started

- yns-worker at second 11.3, AUTOSCALING, ready after 4.9 s
- yns-worker at second 58.1, AUTOSCALING, ready after 4.5 s
- yns-worker at second 63.1, AUTOSCALING, ready after 10.4 s
- yns-worker at second 87.4, AUTOSCALING, ready after 4.7 s
