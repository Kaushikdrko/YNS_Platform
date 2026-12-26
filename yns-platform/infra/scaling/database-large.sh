#!/bin/bash
# Makes the database larger, about 5 minutes. It then costs $0.14 an hour until turn-off.sh.
# The session scripts run this, because they always turn the database off again.
source "$(dirname "$0")/common.sh"

gcloud tasks queues pause scoring --location="$REGION" --project="$PROJECT" --quiet
say "Resizing"
database "$LARGE" --cpu=2 --memory=7680MiB
gcloud tasks queues resume scoring --location="$REGION" --project="$PROJECT" --quiet
look_at_database
