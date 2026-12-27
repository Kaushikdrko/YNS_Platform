# Recovery drill: drill-lost-tasks

**INVALID RUN: 40 tasks were still in the queue.**

- started (UTC): 2026-12-27T17:28:31+00:00
- ended (UTC): 2026-12-27T17:36:17+00:00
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

- answers: 219.8 / 228.4 / 229.5 s, 20 in all
- reports: 208.1 / 332.3 / 333.4 s, 20 in all
- Finish to report, all 40 interviews: 245.9 / 337.9 / 339.9 s, 40 in all
- Reports later than the 5 minutes that the page waits: 10
- Queued again by the sweep, as times: items: answers {'1': 20}, reports {'1': 20}
- Tasks in the queue before it was emptied: 40. After: 40

## Requests

| endpoint | requests | errors |
| --- | --- | --- |
| finish | 40 | none |
