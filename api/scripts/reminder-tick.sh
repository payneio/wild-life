#!/usr/bin/env bash
# Fire any due calendar reminders. Invoked by the castle `calendar-reminders`
# job every 5 minutes; wild-life-api does the actual work (expand occurrences,
# send Web Push, record the ledger). This is just the trigger.
#
# Allowed 15 minutes of silence — three missed runs — before it reads as stale.
exec "$(dirname "$0")/tick.sh" calendar-reminders 900 POST /calendar/reminders/tick
