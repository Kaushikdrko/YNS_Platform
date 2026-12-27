#!/bin/bash
# Checks a prediction of the capacity model: a usual class of 90 (1 unscored answer each),
# with 2 workers and the settings that session B recommends.
source "$(dirname "$0")/common.sh"

[ "$(database_setting settings.tier)" = "$LARGE" ] || stop "the database is not $LARGE"
if all_finished model-w2 && all_finished model-w2-fast; then exit; fi

MANIFEST=.local-logs/staging-seed-1.json
interviews "$MANIFEST" --finish 7 --save 10 --unscored 1

# check NAME [-var NAME=VALUE]
check() {
  local name=$1 run
  shift
  if all_finished "$name"; then return; fi
  workers 2 3 3 2 "$@"
  api --min-instances=2 --max-instances=10 --concurrency=20 \
    --update-env-vars=DB_POOL_SIZE=3,DB_MAX_OVERFLOW=3,DAILY_SESSION_LIMIT=1000 --remove-env-vars=REPORT_QUEUE
  open_queue scoring
  warm_up --manifest "$MANIFEST" --finish 30
  for run in 1 2 3; do
    load "$name-$run" --manifest "$MANIFEST" --finish 90 --spread 10 --all-reports
  done
}

check model-w2
# Two of those three runs got exactly 5 tasks a second, half of the queue's limit of 10, while
# the workers had room. Here only the limit on tasks at once can hold the queue back.
check model-w2-fast -var queue_max_dispatches_per_second=100
say "The check of the model is done"
