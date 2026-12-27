# Recovery drill: drill-lost-tasks

**INVALID RUN: only 31 tasks were in the queue to lose; 1 tasks were still in the queue; 32 tasks ran before the queue was emptied.**

- started (UTC): 2026-12-27T04:27:33+00:00
- ended (UTC): 2026-12-27T04:30:10+00:00
- url: https://yns-api-899993224058.us-central1.run.app
- Gemini: simulated

**Everything came back by itself.**

| Missing at the end | |
| --- | --- |
| answers gone or changed | 0 |
| answers without a score | 0 |
| interviews without a report | 0 |
| reports that leave out an answer | 0 |
| confirmed saves not in the database | 0 |

## Recovery

Median / p95 / most, from the moment the queue was emptied, until the work was saved.

- answers: none
- reports: 75.8 / 138.6 / 140.7 s, 40 in all
- Finish to report, all 40 interviews: 87.0 / 150.5 / 152.8 s, 40 in all
- Reports later than the 5 minutes that the page waits: 0
- Queued again by the sweep, as times: items: answers none, reports {'1': 8}
- Tasks in the queue before it was emptied: 31. After: 1

## Requests

| endpoint | requests | errors |
| --- | --- | --- |
| finish | 40 | none |
