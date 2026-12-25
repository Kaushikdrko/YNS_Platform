# Local development

How to start and stop the app on your machine, using the staging Cloud SQL
database only while you need it.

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
   For the proxy below, `DATABASE_URL` must point to `127.0.0.1:5433`.
   Never commit these files.
3. Install the Cloud SQL proxy and log in to Google Cloud:
   ```bash
   brew install cloud-sql-proxy
   gcloud auth application-default login
   ```

## Start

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
   .venv/bin/uvicorn app.main:app --reload --port 8000
   ```
4. Terminal 3, the web app:
   ```bash
   cd yns-web
   npm run dev
   ```
5. Open http://localhost:3000.

## Stop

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
- **Local runs use real staging services.** Accounts are created in staging
  Firebase, data is written to the staging database, and Gemini calls are billed.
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
