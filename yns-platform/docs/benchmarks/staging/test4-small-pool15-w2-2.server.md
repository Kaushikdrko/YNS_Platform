# Server side: test4-small-pool15-w2-2

Milliseconds are p50 / p95 / max.

- Reports written: 74 of 74 finishes, 15.6 a minute
- Tasks: 518, 110.1 a minute from the first start to the last
- An answer waited for its score: 50939 / 149554 / 190639
- A report waited after the last score: 16449 / 116423 / 263242
- Finish to report written: 137025 / 194775 / 282240
- Refused or failed: 715 x yns-api 500, 196 x yns-worker 503

## yns-api

- Instances that got requests: 1, first at second 0.1
- Most requests at once: 80 in all, 80 in one instance
- Wait for a thread: 93 / 2857 / 4872. Most threads in use: 40.0
- Time in Gemini: -. Most calls at once: 0. Calls: none

| request | count | statuses | ms |
| --- | --- | --- | --- |
| GET /api/reports/{session_id} | 148 | 69 x 200, 60 x 404, 19 x 500 | 443 / 1252 / 2240 |
| GET /api/reports/{session_id}/status | 1059 | 776 x 200, 283 x 500 | 936 / 6503 / 13448 |
| GET /api/sessions/ | 140 | 110 x 200, 30 x 500 | 1979 / 6532 / 10430 |
| GET /api/sessions/{session_id} | 1054 | 804 x 200, 250 x 500 | 942 / 6967 / 12448 |
| POST /api/sessions/{session_id}/finish | 90 | 74 x 200, 16 x 500 | 1029 / 1775 / 1946 |
| POST /api/sessions/{session_id}/turns | 350 | 233 x 200, 117 x 500 | 1641 / 8256 / 15335 |

## yns-worker

- Instances that got requests: 2, first at second 10.3, 10.4
- Most requests at once: 20 in all, 10 in one instance
- Wait for a thread: 0 / 1 / 199. Most threads in use: 9.0
- Time in Gemini: 2579 / 3917 / 4251. Most calls at once: 20. Calls: 530 x evaluate_answer ok, 79 x write_report ok

| request | count | statuses | ms |
| --- | --- | --- | --- |
| POST /tasks/score | 621 | 444 x 200, 177 x 503 | 3962 / 6988 / 10048 |
| POST /tasks/write-report | 98 | 79 x 200, 19 x 503 | 3122 / 5480 / 7464 |

Database processor, one point a minute: 21%, 26%, 21%, 15%, 9%, 15%

## Instances started

None.
