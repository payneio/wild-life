#!/usr/bin/env bash
# The nightly pass over location data: everything the 15-minute tick does, plus
# reclustering place candidates.
#
# Separate from the frequent tick because the two answer questions on different
# timescales. Visits want to be current. "Where do you keep going back to?" reads
# months of history and cannot change in fifteen minutes, so recomputing it that
# often would be pure churn.
exec "$(dirname "$0")/tick.sh" wild-life-location-nightly 129600 POST "/locations/tick?full=true"
