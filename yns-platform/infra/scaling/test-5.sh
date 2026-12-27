#!/bin/bash
# Test 5: overload. 1 worker and 2 API instances get twice what they can handle: 1 finish a
# second (7 tasks each, against 214 a minute) and 20 new interviews a second (against about 9).
source "$(dirname "$0")/common.sh"

[ "$(database_setting settings.tier)" = "$LARGE" ] || stop "the database is not $LARGE"
if all_finished test5-limit40 && all_finished test5-limit20; then exit; fi

# Both instances are kept warm, so this measures capacity and not start-up.
limit() {
  api --concurrency="$1" --min-instances=2 --max-instances=2 \
    --update-env-vars=DB_POOL_SIZE=3,DB_MAX_OVERFLOW=3,DAILY_SESSION_LIMIT=1000
}

workers 1 3 3
limit 40
warm_up --finish 30 --create-rate 20 --duration 60

# 3 minutes, so that the last report still comes within the 5 minutes a student's page waits.
for run in 1 2 3; do
  for count in 40 20; do
    if finished "test5-limit$count-$run"; then continue; fi
    limit "$count"
    load "test5-limit$count-$run" --finish-rate 1 --create-rate 20 --warmup 30 --duration 180
  done
done
say "Test 5 is done"
