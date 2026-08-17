"""One-off: carry `projects.next_action` onto each project's timeline before the column is dropped.

The column is being retired because a next action is not a fact a project stores
— it is the first available task in the scope, and storing it as prose gave one
fact two writers with no act that could ever clear it (ten of the sixteen strings
were written by `import_made_exploration.py` on 2026-07-17 and never touched
again; one of them says "(DONE)").

What the strings *are* is a record of what the project asserted about itself on
the day it was last edited, so that is what they become: one `observation` per
project, subject-linked to it, anchored at the project's `updated_at`, body
verbatim. `source='imported'` because they came from a retired column and cannot
be rebuilt once it is gone — `derived` would invite a rebuild to replace them.

Nothing is promoted to a task. Several of the sixteen are not actions at all
("Get gut moving.", "Paused from CSTF's side — revisit only if de-prioritized"),
and turning prose into a commitment is a rewrite only Paul can make — the
whiteboard's migration rule (S2), applied to a column instead of a buffer.

Idempotent on `source_ref`, so re-running replaces rather than duplicates.

    uv run python scripts/preserve_next_actions.py            # report only
    uv run python scripts/preserve_next_actions.py --apply    # write
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import create_engine, text

sys.path.insert(0, "src")

from wild_life.config import settings  # noqa: E402

SELECT = text(
    """
    SELECT id, name, next_action, updated_at
      FROM wild_life.projects
     WHERE coalesce(next_action, '') <> ''
     ORDER BY updated_at DESC
    """
)

UPSERT_MOMENT = text(
    """
    INSERT INTO wild_life.moments (kind, started_at, title, body, source, source_ref)
    VALUES ('observation', :started_at, 'Next action', :body, 'imported', :ref)
    ON CONFLICT (source_ref) DO UPDATE
       SET started_at = excluded.started_at,
           body       = excluded.body
    RETURNING id
    """
)

UPSERT_LINK = text(
    """
    INSERT INTO wild_life.moment_links (moment_id, role, entity_type, entity_id)
    VALUES (:moment_id, 'subject', 'project', :project_id)
    ON CONFLICT ON CONSTRAINT uq_moment_links_edge DO NOTHING
    """
)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="write (default: report only)")
    args = ap.parse_args()

    engine = create_engine(settings.sync_database_url)
    with engine.begin() as conn:
        rows = list(conn.execute(SELECT))
        for r in rows:
            print(f"  {r.updated_at.date()}  {r.name[:32]:<32}  {r.next_action[:60]}")
        print(f"\n{len(rows)} project(s) with a next action.")

        if not args.apply:
            print("Report only — pass --apply to write.")
            return

        for r in rows:
            moment_id = conn.execute(
                UPSERT_MOMENT,
                {
                    # `updated_at` is a tz-aware datetime and passes through as
                    # itself; there is no date here to anchor at noon.
                    "started_at": r.updated_at,
                    "body": r.next_action,
                    "ref": f"project:{r.id}:next_action",
                },
            ).scalar_one()
            conn.execute(UPSERT_LINK, {"moment_id": moment_id, "project_id": r.id})
        print(f"Wrote {len(rows)} moment(s).")


if __name__ == "__main__":
    main()
