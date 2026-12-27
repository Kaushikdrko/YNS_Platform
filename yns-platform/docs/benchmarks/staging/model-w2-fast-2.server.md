# Server side: model-w2-fast-2

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 193.1 a minute
- Tasks: 180, 429.1 a minute from the first start to the last
- An answer waited for its score: 3497 / 7687 / 7804
- A report waited after the last score: 5925 / 8118 / 8208
- Finish to report written: 16918 / 18451 / 18977
- Refused or failed: none

## yns-api

- Instances that got requests: 3, first at second 0.0, 0.0, 15.5
- Most requests at once: 23 in all, 10 in one instance
- Wait for a thread: 2 / 18 / 147. Most threads in use: 9.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 59 | 59 x 404 | 1 / 1 / 1 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 73 / 196 / 309 |
| GET /api/reports/{session_id}/status | 504 | 504 x 200 | 82 / 190 / 599 |
| GET /api/sessions/ | 140 | 140 x 200 | 72 / 146 / 307 |
| GET /api/sessions/{session_id} | 504 | 504 x 200 | 82 / 188 / 732 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 242 / 550 / 872 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 78 / 141 / 699 |

## yns-worker

- Instances that got requests: 2, first at second 11.3, 11.6
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 7. Most threads in use: 9.0
- Time in Gemini: 2430 / 3841 / 4073. Most calls at once: 20. Calls: 90 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 90 | 90 x 200 | 2970 / 4220 / 4383 |
| POST /tasks/write-report | 90 | 90 x 200 | 2524 / 2743 / 2888 |

Database processor, one point a minute: 12%, 11%, 19%

## Instances started

None.
