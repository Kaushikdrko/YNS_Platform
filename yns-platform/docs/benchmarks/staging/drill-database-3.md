# Recovery drill: drill-database-3

- started (UTC): 2026-12-27T04:35:51+00:00
- ended (UTC): 2026-12-27T04:39:11+00:00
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

- reports: 147.6 / 149.7 / 149.7 s, 9 in all
- Finish to report, all 20 interviews: 21.2 / 176.8 / 177.2 s, 20 in all
- Reports later than the 5 minutes that the page waits: 0
- Queued again by the sweep, as times: items: answers none, reports none
- The database did not answer for 8.3 s (lost 1 times)
- Waiting when it stopped: 9 answers and 9 reports
- Saves confirmed: 440. Failed at first: 5, then saved after 10.4 / 10.4 / 10.4 s, 5 in all

## Requests

| endpoint | requests | errors |
| --- | --- | --- |
| save | 450 | 10 x 500 |
| finish | 20 | none |
