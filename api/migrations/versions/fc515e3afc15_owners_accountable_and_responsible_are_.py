"""owners: accountable and responsible are never empty

An empty accountable or responsible person stood for "unassigned", which in a
system with one principal is never true: work nobody has taken on is still
theirs. Every empty one becomes the principal (`WILD_LIFE_SELF_PERSON_ID`), the
columns become NOT NULL, and their foreign keys stop nulling on delete — a
person's delete hands what they held back to the principal first
(`routers.people`), and a delete that skipped it fails here rather than leaving
a row answering to nobody. See `models.owners`.

Revision ID: fc515e3afc15
Revises: 555851f97153
Create Date: 2026-10-07
"""

from collections.abc import Sequence

from alembic import op

from wild_life.config import settings

revision: str = "fc515e3afc15"
down_revision: str | None = "555851f97153"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"
# (table, column, foreign key name) — the names as they are, one of them older.
OWNERS = (
    ("tasks", "accountable_owner_id", "tasks_accountable_owner_id_fkey"),
    ("tasks", "responsible_id", "tasks_responsible_id_fkey"),
    ("efforts", "accountable_owner_id", "efforts_accountable_owner_id_fkey"),
    ("efforts", "responsible_lead_id", "efforts_responsible_lead_id_fkey"),
    ("areas", "accountable_owner_id", "areas_accountable_owner_id_fkey"),
    ("areas", "responsible_lead_id", "fk_areas_responsible_lead_id_people"),
    ("routines", "responsible_id", "routines_responsible_id_fkey"),
)


def _foreign_keys(on_delete: str) -> None:
    for table, column, fk in OWNERS:
        op.drop_constraint(fk, table, schema=S, type_="foreignkey")
        op.create_foreign_key(
            fk,
            table,
            "people",
            [column],
            ["id"],
            source_schema=S,
            referent_schema=S,
            ondelete=on_delete,
        )


def upgrade() -> None:
    me = settings.self_person_id
    if me is None:
        raise RuntimeError(
            "set WILD_LIFE_SELF_PERSON_ID: empty owners become the principal"
        )
    bind = op.get_bind()
    if not bind.exec_driver_sql(f"SELECT 1 FROM {S}.people WHERE id = '{me}'").scalar():
        raise RuntimeError(f"WILD_LIFE_SELF_PERSON_ID {me} names no person")
    for table, column, _ in OWNERS:
        bind.exec_driver_sql(
            f"UPDATE {S}.{table} SET {column} = '{me}' WHERE {column} IS NULL"
        )
        op.alter_column(table, column, nullable=False, schema=S)
    _foreign_keys("RESTRICT")


def downgrade() -> None:
    # Which rows were empty is not recoverable, and did not mean anything.
    _foreign_keys("SET NULL")
    for table, column, _ in OWNERS:
        op.alter_column(table, column, nullable=True, schema=S)
