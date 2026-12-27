# Server side: test4-small-pool6-w2-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 37.2 a minute
- Tasks: 630, 268.3 a minute from the first start to the last
- An answer waited for its score: 53858 / 100950 / 116086
- A report waited after the last score: 58704 / 92286 / 93983
- Finish to report written: 128471 / 132709 / 135562
- Refused or failed: 19 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.1
- Most requests at once: 80 in all, 80 in one instance
- Wait for a thread: 2632 / 4395 / 5866. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 3 | 3 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 2936 / 9525 / 16600 |
| GET /api/reports/{session_id}/status | 682 | 682 x 200 | 4860 / 9949 / 19961 |
| GET /api/sessions/ | 140 | 140 x 200 | 5159 / 8041 / 13037 |
| GET /api/sessions/{session_id} | 652 | 652 x 200 | 4574 / 9543 / 17805 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 6354 / 13036 / 24435 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 5779 / 10981 / 16453 |

## yns-worker

- Instances that got requests: 2, first at second 4.0, 10.7
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 8. Most threads in use: 9.0
- Time in Gemini: 2538 / 3972 / 4108. Most calls at once: 20. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 4470 / 6311 / 8017 |
| POST /tasks/write-report | 129 | 110 x 200, 19 x 503 | 3957 / 4995 / 6697 |

Database processor, one point a minute: 20%, 20%, 19%, 12%

## Instances started

None.
