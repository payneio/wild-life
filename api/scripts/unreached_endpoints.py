#!/usr/bin/env python3
"""Every API path, and whether any first-party client calls it.

The failure this catches has no other check. A capability with no caller passes
type generation, passes the coverage test, passes every suite — and does not
exist as far as the app is concerned. Seven of the ten gaps found in the
2026-08-05 scenario audit were that shape: a table and an endpoint reachable only
by curl.

**Search every client, not the obvious one.** The first version of this looked at
`web/src` alone and declared `GET /moments/calendar-records` dead; it is the read
side of the ICS importer in `scripts/import_ics.py`, and removing it would have
made a re-import silently non-idempotent. A detector with a blind spot is worse
than none, because it is trusted.

Usage:  uv run python scripts/unreached_endpoints.py
Exit 0 always — this reports, it does not gate. What counts as an acceptable
absence is a judgement (cron ticks, the worker surface, device ingest), and a
list of those in here would rot the way every hand-kept list rots.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# Every place a first-party caller can live. Adding a client means adding it
# here; that is the one maintenance cost, and it is why the docstring above
# argues for it rather than leaving it implied.
CLIENTS = (
    REPO / "web" / "src",
    REPO / "api" / "scripts",
    Path.home() / ".wildpc" / "deployments" / "jobs",
)
# The generated types name every path by construction, so they would make every
# endpoint look called.
EXCLUDE = ("schema.gen.ts", "openapi.json", "unreached_endpoints.py")


def _client_text() -> str:
    out: list[str] = []
    for root in CLIENTS:
        if not root.exists():
            continue
        found = subprocess.run(
            ["grep", "-rh", "--binary-files=without-match", "", str(root)],
            capture_output=True,
            text=True,
        ).stdout
        out.append(found)
    text = "\n".join(out)
    for name in EXCLUDE:
        for path in REPO.rglob(name):
            try:
                text = text.replace(path.read_text(errors="ignore"), "")
            except OSError:
                pass
    return text


def main() -> None:
    spec = json.loads((REPO / "api" / "openapi.json").read_text())
    haystack = _client_text()
    unreached: list[str] = []

    for path in sorted(spec["paths"]):
        literals = [s for s in path.strip("/").split("/") if not s.startswith("{")]
        if not literals:
            continue
        # The last literal segment, preceded by a slash or a quote — which is
        # what survives every way a URL gets built here: a bare string in the
        # registry, an f-string in a script, a backtick template in a hook.
        #
        # One rule for both depths, because splitting them is how the first
        # version missed `/stream`: its single segment is written
        # `${BASE_URL}/stream`, and the bare-string probes did not consider
        # backticks. A detector that is wrong in one arm gets trusted for both.
        tail = literals[-1]
        called = re.search(rf"""[/"'`]{re.escape(tail)}\b""", haystack) is not None
        if not called:
            unreached.append(path)

    print(f"{len(spec['paths'])} paths · {len(unreached)} with no first-party caller\n")
    for path in unreached:
        print(f"  {path}")
    print(
        "\nNot every absence is a defect: cron ticks, device ingest and the"
        "\nworker surface are called by things that are not clients of this app."
        "\nAn absence that is none of those is a feature that does not exist."
    )


if __name__ == "__main__":
    main()
