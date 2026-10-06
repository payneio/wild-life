"""resources are retired

A resource was a link kept about a thing, and the system already has two
places for that: an effort's purpose for the few that stay put (a repo, a
workspace folder) and its Log for what turns up along the way. The table came
with the starting schema (a PARA-style "Resources" slot) and was filled once,
by an import on 2026-07-17; two rows were ever edited. On 2026-10-05 the
seventy were moved through the API before this ran — places into purpose, finds
into the Log, the unfiled and the orphaned onto the whiteboard — so it is empty
here; the pre-migration dump in ~/wild-life-backups holds it as it was.

Links naming a resource are removed, since nothing is left at the other end;
mentions in prose keep their label and lose the link.

Revision ID: 0b4df920a61d
Revises: ca8593bdffd8
Create Date: 2026-10-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0b4df920a61d"
down_revision: str | None = "ca8593bdffd8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def upgrade() -> None:
    left = op.get_bind().exec_driver_sql(f"SELECT count(*) FROM {S}.resources").scalar()
    if left:
        raise RuntimeError(
            f"{left} resources remain; move them before retiring the table"
        )
    for table, col in (
        ("moment_links", "entity_type"),
        ("rule_links", "entity_type"),
        ("entity_links", "source_type"),
        ("entity_links", "target_type"),
    ):
        op.execute(f"DELETE FROM {S}.{table} WHERE {col} = 'resource'")
    op.execute(
        f"UPDATE {S}.moments SET body = regexp_replace(body, "
        r"'\[@([^\]]+)\]\(resource\:[0-9a-fA-F-]+\)', '@\1', 'g') "
        r"WHERE body ~ '\]\(resource\:'"
    )
    op.drop_table("resources", schema=S)


def downgrade() -> None:
    raise RuntimeError(
        "resources were retired on purpose; restore the table from the "
        "pre-migration dump in ~/wild-life-backups if it is wanted back"
    )
