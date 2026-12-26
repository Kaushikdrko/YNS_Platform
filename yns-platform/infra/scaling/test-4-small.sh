#!/bin/bash
# Test 4, first half: running out of connections on the small database (22 usable).
source "$(dirname "$0")/common.sh"

[ "$(database_setting settings.tier)" = "$SMALL" ] || stop "the database is not $SMALL"

setup() { # POOL OVERFLOW WORKERS
  local name="test4-small-pool$(($1 + $2))-w$3"
  if all_finished "$name"; then return; fi
  workers "$3" "$1" "$2"
  api --min-instances=0 --max-instances=1 --update-env-vars="DB_POOL_SIZE=$1,DB_MAX_OVERFLOW=$2"
  local run
  for run in 1 2 3; do
    load "$name-$run" --finish 90 --spread 10
  done
}

setup 3 3 2
setup 3 3 4
setup 5 10 1
setup 5 10 2
say "Test 4, first half, is done"
