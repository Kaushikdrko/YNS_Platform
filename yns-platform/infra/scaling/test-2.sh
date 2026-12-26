#!/bin/bash
# Test 2: 80, 40 and 20 requests at once per API instance, with 20 new interviews a second.
source "$(dirname "$0")/common.sh"

[ "$(database_setting settings.tier)" = "$LARGE" ] || stop "the database is not $LARGE"
if all_finished test2-limit80 && all_finished test2-limit40 && all_finished test2-limit20; then exit; fi

# Every update makes a new version, so each run starts from one instance. Extra ones from the
# run before would otherwise stay for up to 15 minutes.
limit() {
  api --concurrency="$1" --min-instances=0 --max-instances=10 \
    --update-env-vars=DB_POOL_SIZE=3,DB_MAX_OVERFLOW=3,DAILY_SESSION_LIMIT=1000
}

limit 80
warm_up --create-rate 20 --duration 60

# In turns, so that anything that changes during the hour affects each limit alike.
for run in 1 2 3; do
  for count in 80 40 20; do
    if finished "test2-limit$count-$run"; then continue; fi
    limit "$count"
    load "test2-limit$count-$run" --create-rate 20 --duration 240
  done
done
say "Test 2 is done"
