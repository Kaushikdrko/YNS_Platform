#!/bin/bash
# Session A: test 4 on the small database, then the larger one with test 1. About 2 hours.
# Turns everything off at the end, also after a failure or Ctrl+C. Run turn-on.sh, the
# tunnel and the seed first.
source "$(dirname "$0")/common.sh"
HERE=../infra/scaling

trap 'trap "" INT TERM HUP; bash "$HERE/turn-off.sh"' EXIT
trap 'exit 1' INT TERM HUP

look_at_database
if [ "$(database_setting settings.tier)" = "$SMALL" ]; then
  bash "$HERE/test-4-small.sh"
  bash "$HERE/database-large.sh"
fi
bash "$HERE/test-1.sh"
say "All tests of session A are done"
