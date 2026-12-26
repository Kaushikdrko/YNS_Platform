#!/bin/bash
# Test 6: reports and scores in one queue, or one queue each with half of the same limits.
source "$(dirname "$0")/common.sh"

[ "$(database_setting settings.tier)" = "$LARGE" ] || stop "the database is not $LARGE"
if all_finished test6-shared && all_finished test6-separate; then exit; fi

# queues shared|separate: for the worker and the API, which both send reports to a queue.
now=
queues() {
  if [ "$now" = "$1" ]; then return; fi
  local settings=DB_POOL_SIZE=3,DB_MAX_OVERFLOW=3,DAILY_SESSION_LIMIT=1000
  if [ "$1" = separate ]; then
    workers 1 3 3 1 -var report_queue_in_use=true
    api --min-instances=2 --max-instances=10 --concurrency=20 \
      --update-env-vars="$settings,REPORT_QUEUE=projects/$PROJECT/locations/$REGION/queues/reports"
  else
    workers 1 3 3
    api --min-instances=2 --max-instances=10 --concurrency=20 \
      --update-env-vars="$settings" --remove-env-vars=REPORT_QUEUE
  fi
  open_queue scoring
  open_queue reports
  now=$1
  warm_up --finish 10 --spread 5 --duration 20
}

# Mixed, so that anything that changes with time affects both alike, with 4 changes and not 6.
for name in shared-1 separate-1 separate-2 shared-2 shared-3 separate-3; do
  if finished "test6-$name"; then continue; fi
  queues "${name%-*}"
  load "test6-$name" --finish 50 --spread 10
done
say "Test 6 is done"
