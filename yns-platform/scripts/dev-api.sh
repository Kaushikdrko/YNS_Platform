#!/usr/bin/env bash
# Run the API against a local Postgres instead of the staging database.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
url=postgresql+psycopg2://postgres:postgres@127.0.0.1:5434/yns

docker compose -f "$root/docker-compose.dev.yml" up -d --wait

cd "$root/yns-api"
MIGRATION_DATABASE_URL="$url" .venv/bin/alembic upgrade head

# A variable set here wins over the DATABASE_URL in .env.
echo "Using the local database, not staging."
DATABASE_URL="$url" exec .venv/bin/uvicorn app.main:app --reload --port 8000
