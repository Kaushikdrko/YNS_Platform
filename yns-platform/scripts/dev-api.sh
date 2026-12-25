#!/usr/bin/env bash
# Run the API against a local Postgres instead of the staging database.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
url=postgresql+psycopg2://postgres:postgres@127.0.0.1:5434/yns

docker compose -f "$root/docker-compose.dev.yml" up -d --wait

cd "$root/yns-api"
MIGRATION_DATABASE_URL="$url" .venv/bin/alembic upgrade head

# Resume files stay on this machine. Outside yns-api, so that saving one doesn't
# restart the server through --reload.
export RESUME_STORAGE_DIR="$root/.local-resumes"

# Testing needs more interviews a day than a student does.
export DAILY_SESSION_LIMIT="${DAILY_SESSION_LIMIT:-100}"

# Keep a copy of the logs, which hold no student text, for scripts/ai_baseline.py.
# tee ignores Ctrl+C so that it still gets the server's last lines.
mkdir -p "$root/.local-logs"

# A variable set here wins over the DATABASE_URL in .env.
echo "Using the local database, not staging."
DATABASE_URL="$url" .venv/bin/uvicorn app.main:app --reload --port 8000 2>&1 |
  tee -ia "$root/.local-logs/api.log"
