# Local development

How to start and stop the app on your machine. Use the local database for
everyday work, and the staging Cloud SQL database only to check the Google Cloud
setup.

All paths below are relative to `yns-platform/`.

## One-time setup

1. Install dependencies:
   ```bash
   cd yns-api
   python3 -m venv .venv
   .venv/bin/pip install -r requirements-dev.txt
   cd ../yns-web
   npm ci
   ```
   CI and Docker use Python 3.11 and Node 20.
2. Create `yns-api/.env` and `yns-web/.env.local` (see the `.example` files).
   `DATABASE_URL` is only used with staging, where it must point to
   `127.0.0.1:5433`. Voice input needs `VOICE_BUCKET`, normally
   `yns-interview-staging-voice-temp`. Never commit these files.
3. Log in to Google Cloud. Firebase sign-in and Gemini need this with either
   database. Firebase also needs the second command, or sign-up and sign-in fail:
   ```bash
   gcloud auth application-default login
   gcloud auth application-default set-quota-project yns-interview-staging
   ```
4. Install Docker. To use staging as well: `brew install cloud-sql-proxy`.

## Run with the local database

1. Terminal 1. This starts Postgres, applies the migrations and runs the API:
   ```bash
   ./scripts/dev-api.sh
   ```
2. Terminal 2, the web app:
   ```bash
   cd yns-web
   npm run dev
   ```
3. Open http://localhost:3000.

Resume files are saved in `.local-resumes/` (ignored by git), not Supabase.
Delete the folder when you delete the local database.

Logs also go to `.local-logs/api.log` (ignored by git, no student text). For AI speed
and cost per session, run this from `yns-api/`:
`.venv/bin/python scripts/ai_baseline.py ../.local-logs/api.log`

The script allows 100 interviews a day. To see the daily limit screen, start it with
`DAILY_SESSION_LIMIT=1 ./scripts/dev-api.sh`.

The database starts empty. Sign in with your usual account, and the app takes you
through onboarding again, because profiles and sessions made on staging aren't
copied.

To stop, press `Ctrl+C` in both terminals, then run
`docker compose -f docker-compose.dev.yml down`. Your data is kept. Add `-v` to
delete it and start again.

### Company briefs in job-posting practice

Company research is off by default. To enable it, install the current API
requirements and set `COMPANY_RESEARCH_ENABLED=true` and `TAVILY_API_KEY` in the
local API environment. Use an approved Vertex AI project for Gemini. A research
request can use Tavily credits and incur Gemini charges.

In job-posting practice, save the posting, then select **Research this company**.
You can start the interview while research runs. The API keeps a completed brief
in memory for up to one hour. Restarting the API or reaching another process can
clear the result from view. The interview can still start.

The [offline evaluation guide](../yns-api/evals/company_research/README.md) has a
credential-free check of the workflow and the examples reviewed against public
employer pages.

## Run with the staging database

1. Turn the database on, and wait for the command to finish:
   ```bash
   gcloud sql instances patch yns-interview-postgres --activation-policy=ALWAYS --project=yns-interview-staging
   ```
2. Terminal 1, the database proxy (leave it running):
   ```bash
   cloud-sql-proxy --port 5433 yns-interview-staging:us-central1:yns-interview-postgres
   ```
   Wait for `ready for new connections`.
3. Terminal 2, the API:
   ```bash
   cd yns-api
   .venv/bin/uvicorn app.main:app --reload --port 8000 --env-file ~/.yns-staging.env
   ```
   That file holds the staging credentials. `scripts/protect_staging.py apply` creates it and
   keeps it away from coding agents.
4. Terminal 3, the web app:
   ```bash
   cd yns-web
   npm run dev
   ```
5. Open http://localhost:3000.

### Stop staging

1. Press `Ctrl+C` in the web, API and proxy terminals.
2. Turn the database off:
   ```bash
   gcloud sql instances patch yns-interview-postgres --activation-policy=NEVER --project=yns-interview-staging
   ```
3. Confirm it is off. The output should start with `NEVER`:
   ```bash
   gcloud sql instances describe yns-interview-postgres --project=yns-interview-staging --format="value(settings.activationPolicy,state)"
   ```

Stopping the proxy does **not** stop the database. Step 2 is what stops
instance charges. Storage and backups are still billed while it is off.

## Things to know

- **The deployed staging app uses the same database.** It cannot read or save
  data while the instance is off, so check that nobody else needs it first.
- **Local runs still use other real services,** whichever database you choose:
  staging Firebase for accounts, Google Cloud for voice recordings, and Gemini.
  Gemini and voice calls are billed. Resume files go to Supabase unless
  `RESUME_STORAGE_DIR` is set, as `scripts/dev-api.sh` does.
- **`OTP_BYPASS=true`** in `yns-api/.env` accepts any signup code, except for
  Champion-listed emails, which still need the real code. Accounts made with the
  bypass are unverified. The API only starts with it on when `GCP_PROJECT_ID` is
  `yns-interview-staging`. Use it only for local development.

## Checks

These need no Google Cloud access and no staging database.

1. Start the test database (Postgres 17 in Docker, on `127.0.0.1:55432`):
   ```bash
   docker compose -f docker-compose.test.yml up -d --wait
   ```
2. Run every API and web check:
   ```bash
   ./scripts/check.sh
   ```
3. Stop the test database. Its data is thrown away:
   ```bash
   docker compose -f docker-compose.test.yml down
   ```

Run these from `yns-platform/`. Without the test database, database tests are
skipped and the script exits with status 2. Each database test makes its own
database and drops it afterwards.

For schema changes, see [migrations/README.md](migrations/README.md).
