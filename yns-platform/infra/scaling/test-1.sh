#!/bin/bash
# Test 1: 1, 2 and 4 workers. Then test 4, second half: 4 workers with the small pools.
source "$(dirname "$0")/common.sh"

[ "$(database_setting settings.tier)" = "$LARGE" ] || stop "the database is not $LARGE"

# The same API throughout, with room to spare, so that only the worker changes.
api --min-instances=2 --max-instances=4 --update-env-vars=DB_POOL_SIZE=5,DB_MAX_OVERFLOW=10

for count in 1 2 4; do
  if all_finished "test1-w$count"; then continue; fi
  workers "$count" 5 10
  for run in 1 2 3; do
    load "test1-w$count-$run" --finish 90 --spread 10
  done
done

if ! all_finished test4-large-pool6-w4; then
  workers 4 3 3
  for run in 1 2 3; do
    load "test4-large-pool6-w4-$run" --finish 90 --spread 10
  done
fi
say "Test 1 and the second half of test 4 are done"
