#!/usr/bin/env bash
# Run one scheduled tick and report how it went — S44.
#
#   tick.sh <job-name> <expect-within-seconds> <method> <path>
#
# The reporting lives here rather than in the endpoint because only an outside
# observer can record the failure of the thing observed: a request that 500s
# cannot write the row saying it did. That also makes this the *single* writer of
# a job's standing, which is the property the model is built on.
#
# Two things this fixes, both of which cost real time on 2026-08-05:
#   • `curl -f` discards the response body, so a 500 arrived as "error 22" and
#     the cause ("column sent_reminders.moment_id does not exist") lived only in
#     the API log. We capture the body and report it.
#   • A failing job announced itself to `journalctl` and nowhere else, for 45
#     minutes, while push reminders were dead.
#
# Still exits non-zero on failure, so systemd's own view stays truthful.
set -uo pipefail

: "${WILD_LIFE_API_URL:=http://localhost:9005}"

job="$1"
expect_within="$2"
method="$3"
path="$4"

auth=(-H "Authorization: Bearer ${WILD_LIFE_TOKEN}" -H "Content-Type: application/json")

# -f is deliberately absent: it would throw away the body, which is the half
# worth having. The status code comes back on its own line instead.
response=$(curl -sS -X "$method" "${WILD_LIFE_API_URL}${path}" "${auth[@]}" \
  -w $'\n%{http_code}' 2>&1)
status="${response##*$'\n'}"
body="${response%$'\n'*}"

if [[ "$status" =~ ^2[0-9][0-9]$ ]]; then
  ok=true
  detail=null
  rc=0
else
  ok=false
  # Truncated: a Python traceback is thousands of characters and the first line
  # is the one that names the fault.
  detail=$(printf '%s' "HTTP ${status}: ${body}" | head -c 2000 |
    python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')
  rc=1
  echo "${job}: HTTP ${status} — ${body}" >&2
fi

# Best-effort: a ledger that could fail the job it reports on would be worse
# than no ledger. If this cannot be written the job reads as stale instead,
# which is the case staleness exists to cover.
curl -sS -X POST "${WILD_LIFE_API_URL}/ops/jobs/${job}" "${auth[@]}" \
  -d "{\"ok\": ${ok}, \"detail\": ${detail}, \"expect_within_seconds\": ${expect_within}}" \
  >/dev/null 2>&1 || echo "${job}: could not reach the job ledger" >&2

exit "$rc"
