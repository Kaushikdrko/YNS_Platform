# Recovery drill: drill-dead-worker

- started (UTC): 2026-12-27T04:46:20+00:00
- ended (UTC): 2026-12-27T05:00:01+00:00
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

Median / p95 / most, from the moment a worker took the work and died, until another one had saved it.

- answers: 194.7 / 235.1 / 245.3 s, 25 in all
- reports: 260.7 / 398.3 / 424.5 s, 25 in all
- Finish to report, all 25 interviews: 728.4 / 775.7 / 778.7 s, 25 in all
- Reports later than the 5 minutes that the page waits: 25
- Queued again by the sweep, as times: items: answers {'1': 18}, reports {'1': 16, '2': 5}

## Requests

| endpoint | requests | errors |
| --- | --- | --- |
| finish | 25 | none |
