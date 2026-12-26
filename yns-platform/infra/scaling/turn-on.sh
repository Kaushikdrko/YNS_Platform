#!/bin/bash
# Starts the small database and opens the queue. The sweep stays paused during the tests.
source "$(dirname "$0")/common.sh"

say "Starting the database"
database "$SMALL" --activation-policy=always

say "Checking the fake Gemini"
check_serving yns-api
check_serving yns-worker
[ "$(sweep_state)" = PAUSED ] || stop "the sweep is not paused"

# The name tells the API's connections from the worker's (scripts/staging_database.py).
say "Naming the API's connections"
api --update-env-vars=PGAPPNAME=yns-api

gcloud tasks queues resume scoring --location="$REGION" --project="$PROJECT" --quiet
say "Ready. Start the tunnel in Terminal B"
