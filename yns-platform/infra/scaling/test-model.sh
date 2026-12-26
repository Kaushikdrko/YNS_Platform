#!/bin/bash
# Checks a prediction of the capacity model: a usual class of 90 (1 unscored answer each),
# with 2 workers and the settings that session B recommends.
source "$(dirname "$0")/common.sh"

[ "$(database_setting settings.tier)" = "$LARGE" ] || stop "the database is not $LARGE"
if all_finished model-w2; then exit; fi

workers 2 3 3
api --min-instances=2 --max-instances=10 --concurrency=20 \
  --update-env-vars=DB_POOL_SIZE=3,DB_MAX_OVERFLOW=3,DAILY_SESSION_LIMIT=1000 --remove-env-vars=REPORT_QUEUE
open_queue scoring

MANIFEST=.local-logs/staging-seed-1.json
interviews "$MANIFEST" --finish 5 --save 10 --unscored 1
warm_up --manifest "$MANIFEST" --finish 30

for run in 1 2 3; do
  load "model-w2-$run" --manifest "$MANIFEST" --finish 90 --spread 10 --all-reports
done
say "The check of the model is done"
