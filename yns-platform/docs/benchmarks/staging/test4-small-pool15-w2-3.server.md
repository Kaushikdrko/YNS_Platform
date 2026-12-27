# Server side: test4-small-pool15-w2-3

Milliseconds are p50 / p95 / max.

- Reports written: 81 of 81 finishes, 15.9 a minute
- Tasks: 567, 111.8 a minute from the first start to the last
- An answer waited for its score: 29199 / 144704 / 198120
- A report waited after the last score: 59198 / 155814 / 223878
- Finish to report written: 136650 / 202975 / 296675
- Refused or failed: 595 x yns-api 500, 148 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.0
- Most requests at once: 67 in all, 67 in one instance
- Wait for a thread: 11 / 879 / 2985. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 12 | 12 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 162 | 74 x 200, 62 x 404, 26 x 500 | 576 / 1863 / 7928 |
| GET /api/reports/{session_id}/status | 1224 | 973 x 200, 251 x 500 | 760 / 4176 / 12263 |
| GET /api/sessions/ | 140 | 124 x 200, 16 x 500 | 183 / 2190 / 5965 |
| GET /api/sessions/{session_id} | 1223 | 978 x 200, 245 x 500 | 704 / 4462 / 14270 |
| POST /api/sessions/{session_id}/finish | 90 | 81 x 200, 9 x 500 | 1307 / 2701 / 3308 |
| POST /api/sessions/{session_id}/turns | 350 | 302 x 200, 48 x 500 | 196 / 3679 / 9443 |

## yns-worker

- Instances that got requests: 2, first at second 10.9, 10.9
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 55. Most threads in use: 9.0
- Time in Gemini: 2534 / 3975 / 4246. Most calls at once: 20. Calls: 542 x evaluate_answer ok, 89 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 601 | 486 x 200, 115 x 503 | 3247 / 7999 / 10441 |
| POST /tasks/write-report | 116 | 83 x 200, 33 x 503 | 2746 / 7466 / 8485 |

Database processor, one point a minute: 15%, 34%, 34%, 19%, 12%, 8%, 7%

## Instances started

None.
