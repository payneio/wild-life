#!/usr/bin/env bash
# Send the daily morning digest push. Driven by the castle calendar-digest job.
# Daily, so a day and a half of silence is the point at which it has been missed.
exec "$(dirname "$0")/tick.sh" calendar-digest 129600 POST /nudges/digest
