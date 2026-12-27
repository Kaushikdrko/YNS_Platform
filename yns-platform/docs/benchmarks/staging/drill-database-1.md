# Recovery drill: drill-database-1

- started (UTC): 2026-12-27T04:30:12+00:00
- ended (UTC): 2026-12-27T04:32:30+00:00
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

- reports: 30.1 / 32.3 / 86.9 s, 20 in all
- Finish to report, all 20 interviews: 61.0 / 72.5 / 127.6 s, 20 in all
- Reports later than the 5 minutes that the page waits: 0
- Queued again by the sweep, as times: items: answers none, reports none
- The database did not answer for 8.1 s (lost 1 times)
- Waiting when it stopped: 82 answers and 20 reports
- Saves confirmed: 295. Failed at first: 5, then saved after 10.5 / 10.5 / 10.5 s, 5 in all

## Requests

| endpoint | requests | errors |
| --- | --- | --- |
| save | 305 | 10 x 500 |
| finish | 20 | none |
