# Server side: test4-large-pool6-w4-3

Milliseconds are p50 / p95 / max.

- Reports written: 90 of 90 finishes, 114.1 a minute
- Tasks: 630, 848.1 a minute from the first start to the last
- An answer waited for its score: 14231 / 28366 / 29645
- A report waited after the last score: 16914 / 28717 / 29484
- Finish to report written: 38972 / 40343 / 40798
- Refused or failed: 1 x yns-worker 503

## yns-api

- Instances that got requests: 3, first at second 0.1, 0.1, 12.7
- Most requests at once: 27 in all, 14 in one instance
- Wait for a thread: 2 / 16 / 185. Most threads in use: 13.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET | 3 | 3 x 404 | 1 / 2 / 2 |
| GET /api/reports/{session_id} | 180 | 90 x 200, 90 x 404 | 63 / 136 / 243 |
| GET /api/reports/{session_id}/status | 709 | 709 x 200 | 67 / 206 / 639 |
| GET /api/sessions/ | 140 | 140 x 200 | 66 / 111 / 676 |
| GET /api/sessions/{session_id} | 709 | 709 x 200 | 70 / 187 / 851 |
| POST /api/sessions/{session_id}/finish | 90 | 90 x 200 | 287 / 443 / 513 |
| POST /api/sessions/{session_id}/turns | 350 | 350 x 200 | 71 / 160 / 1017 |

## yns-worker

- Instances that got requests: 4, first at second 10.5, 10.5, 10.6, 10.7
- Most requests at once: 40 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 14. Most threads in use: 9.0
- Time in Gemini: 2547 / 3950 / 4104. Most calls at once: 40. Calls: 540 x evaluate_answer ok, 90 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 540 | 540 x 200 | 2826 / 4161 / 4377 |
| POST /tasks/write-report | 92 | 91 x 200, 1 x 503 | 2557 / 2730 / 2827 |

Database processor, one point a minute: 23%, 21%, 12%

## Instances started

None.
