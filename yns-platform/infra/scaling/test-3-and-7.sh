#!/bin/bash
# Test 3: a burst and 15 steady minutes, with workers that start from zero.
# Test 7: one student's report from zero, and with one warm instance of each service.
# Together, because both wait 16 minutes or more for the instances to stop.
source "$(dirname "$0")/common.sh"

[ "$(database_setting settings.tier)" = "$LARGE" ] || stop "the database is not $LARGE"

IDLE=960
ONE_STUDENT="--finish 1 --spread 0 --save-rate 0 --history-rate 0 --all-reports"

# api_settings MIN MAX CONCURRENCY POOL OVERFLOW
api_settings() {
  api --min-instances="$1" --max-instances="$2" --concurrency="$3" \
    --update-env-vars="DB_POOL_SIZE=$4,DB_MAX_OVERFLOW=$5,DAILY_SESSION_LIMIT=1000" --remove-env-vars=REPORT_QUEUE
}

# The API as session B recommends it. A steady run follows a cold one, so it starts from the
# one worker that is warm then.
if ! all_finished test7-zero || ! all_finished test3-steady; then
  workers 4 3 3 0
  api_settings 0 10 20 3 3
  for run in 1 2 3; do
    if finished "test7-zero-$run" && ! finished "test3-steady-$run"; then
      # After a restart, the steady run still needs the same start.
      # shellcheck disable=SC2086
      warm_up --cold --idle "$IDLE" $ONE_STUDENT
    fi
    # shellcheck disable=SC2086
    load "test7-zero-$run" --cold --idle "$IDLE" $ONE_STUDENT
    load "test3-steady-$run" --finish-rate 0.5 --warmup 30 --duration 900
  done
fi

# The API as in test 4 with the larger database, so that only the workers' start differs from
# test4-large-pool6-w4.
if ! all_finished test3-burst; then
  workers 4 3 3 0
  api_settings 2 4 80 5 10
  for run in 1 2 3; do
    load "test3-burst-$run" --idle "$IDLE" --finish 90 --spread 10
  done
fi

if ! all_finished test7-warm; then
  workers 4 3 3 1
  api_settings 1 10 20 3 3
  for run in 1 2 3; do
    # shellcheck disable=SC2086
    load "test7-warm-$run" --warmup 0 $ONE_STUDENT
  done
fi
say "Tests 3 and 7 are done"
