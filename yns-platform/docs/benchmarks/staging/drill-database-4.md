# Recovery drill: drill-database-4

- started (UTC): 2026-12-27T04:39:13+00:00
- ended (UTC): 2026-12-27T04:42:17+00:00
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

Median / p95 / most, from the database's first reply after the restart, until each waiting report was saved.

- reports: 132.2 / 135.4 / 135.4 s, 8 in all
- Finish to report, all 20 interviews: 20.9 / 159.0 / 161.4 s, 20 in all
- Reports later than the 5 minutes that the page waits: 0
- Queued again by the sweep, as times: items: answers none, reports {'1': 5}
- The database did not answer for 8.3 s (lost 1 times)
- Waiting when it stopped: 5 answers and 8 reports
- Saves confirmed: 405. Failed at first: 5, then saved after 10.4 / 10.4 / 10.4 s, 5 in all

## Requests

| endpoint | requests | errors |
| --- | --- | --- |
| save | 415 | 10 x 500 |
| finish | 20 | none |
