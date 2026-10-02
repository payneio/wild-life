"""effort replaces program and project

One nestable container where there were two rungs. Every difference between a
program and a project was finishability, a facet one side happened to carry, an
asymmetry nobody chose, or the fixed depth itself — and the ladder made you
decide finishability at the moment of filing. CSTF Networking and Fundraising
were made as projects only because a program's page could not hold a task (S51).

Ids are kept, so every soft reference survives by changing its type string and
nothing else. Programs become root efforts under their area; projects become
their program's children, ranked in the order they were created. Statuses fold
into one vocabulary: `resolved` and `archived` named no cause and become
`completed` (decided 2026-10-01); a program's `monitoring` stays what it was.

Mention tokens in prose (`[@Name](project:<id>)`) are rewritten with them, or
the links in 52 moments would point at a type that no longer exists.
`moments.source_ref` is not: `project:<id>:next_action` records where a
preserved note came from at the time it was written, and it is a key, not a
link. Nor is `change_log`, which is a history of tables that did exist.

`wild_life.effort_subtree` is the one place the tree is walked. It is a
function, not a CTE in Python, because `Effort`'s derived columns need it
correlated per row and the hierarchy helpers need it from a fixed root, and two
definitions of "beneath" would drift.

Revision ID: 6fe5bd4cdca7
Revises: 364187bff9e2
Create Date: 2026-10-01 18:46:59.539909
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "6fe5bd4cdca7"
down_revision: str | None = "364187bff9e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"
GAP = 1024.0

# Every soft (type, id) column that can name a program or a project. `merge.py`'s
# SOFT_POLY is the same list for the same reason, plus the ones a merge cannot
# reach because they can never name a person.
SOFT = [
    ("tasks", "scope_type"),
    ("outcomes", "entity_type"),
    ("metrics", "entity_type"),
    ("metric_groups", "entity_type"),
    ("moment_links", "entity_type"),
    ("rule_links", "entity_type"),
    ("resources", "entity_type"),
    ("decisions", "entity_type"),
    ("entity_links", "source_type"),
    ("entity_links", "target_type"),
    ("dependencies", "dependent_type"),
    ("dependencies", "blocker_type"),
    ("sent_reminders", "subject_type"),
    ("intention_moments", "intention_type"),
]

# Typed foreign keys to programs, which become foreign keys to efforts.
FKS = ["medications", "protocols", "routines"]

SUBTREE = f"""
CREATE OR REPLACE FUNCTION {S}.effort_subtree(root uuid, prune text[] DEFAULT '{{}}')
RETURNS TABLE (id uuid, path double precision[])
LANGUAGE sql STABLE AS $$
    WITH RECURSIVE t(id, path) AS (
        SELECT e.id, ARRAY[]::double precision[]
          FROM {S}.efforts e
         WHERE e.id = root
        UNION ALL
        SELECT c.id, t.path || c.position
          FROM {S}.efforts c
          JOIN t ON c.parent_id = t.id
         WHERE NOT (c.status = ANY (prune))
    ) CYCLE id SET is_cycle USING seen
    SELECT t.id, t.path FROM t WHERE NOT t.is_cycle
$$;
"""


def upgrade() -> None:
    op.create_table(
        "efforts",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=True),
        sa.Column("area_id", sa.UUID(), nullable=True),
        sa.Column("parent_id", sa.UUID(), nullable=True),
        sa.Column("position", sa.Float(), server_default="0", nullable=False),
        sa.Column("status", sa.Text(), server_default="proposed", nullable=False),
        sa.Column("priority", sa.Text(), server_default="medium", nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("ended_date", sa.Date(), nullable=True),
        sa.Column("accountable_owner_id", sa.UUID(), nullable=True),
        sa.Column("responsible_lead_id", sa.UUID(), nullable=True),
        sa.Column("review_frequency", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column(
            "involves",
            postgresql.ARRAY(sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(area_id IS NULL) <> (parent_id IS NULL)", name="ck_efforts_one_parent"
        ),
        sa.ForeignKeyConstraint(["area_id"], [f"{S}.areas.id"]),
        sa.ForeignKeyConstraint(["parent_id"], [f"{S}.efforts.id"]),
        sa.ForeignKeyConstraint(
            ["accountable_owner_id"], [f"{S}.people.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["responsible_lead_id"], [f"{S}.people.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        schema=S,
    )
    for col in (
        "area_id",
        "parent_id",
        "position",
        "accountable_owner_id",
        "responsible_lead_id",
    ):
        op.create_index(
            op.f(f"ix_{S}_efforts_{col}"), "efforts", [col], unique=False, schema=S
        )

    # Programs → root efforts. A program with no area has nowhere to stand in a
    # one-parent tree, and the CHECK refuses it; none existed when this was
    # written, so a failure here means one was made since and wants filing.
    op.execute(f"""
        INSERT INTO {S}.efforts (
            id, name, purpose, area_id, parent_id, position, status, priority,
            start_date, target_date, ended_date, accountable_owner_id,
            responsible_lead_id, review_frequency, category, involves,
            created_at, updated_at
        )
        SELECT id, name, purpose, area_id, NULL,
               {GAP} * row_number() OVER (PARTITION BY area_id ORDER BY name),
               CASE status WHEN 'resolved' THEN 'completed' ELSE status END,
               'medium', start_date, NULL, ended_date, accountable_owner_id,
               responsible_lead_id, review_frequency, category, involves,
               created_at, updated_at
          FROM {S}.programs
    """)
    # Projects → their program's children. `reporting_cadence` is not carried:
    # nothing ever read it.
    op.execute(f"""
        INSERT INTO {S}.efforts (
            id, name, purpose, area_id, parent_id, position, status, priority,
            start_date, target_date, ended_date, accountable_owner_id,
            responsible_lead_id, review_frequency, category, involves,
            created_at, updated_at
        )
        SELECT id, name, purpose, NULL, program_id,
               {GAP} * row_number() OVER (PARTITION BY program_id ORDER BY created_at),
               CASE status WHEN 'archived' THEN 'completed' ELSE status END,
               priority, start_date, target_date, NULL, accountable_owner_id,
               responsible_lead_id, review_frequency, NULL, '{{}}',
               created_at, updated_at
          FROM {S}.projects
    """)

    for table in FKS:
        op.drop_constraint(
            f"{table}_program_id_fkey", table, schema=S, type_="foreignkey"
        )
        op.drop_index(f"ix_{S}_{table}_program_id", table_name=table, schema=S)
        op.alter_column(table, "program_id", new_column_name="effort_id", schema=S)
        op.create_foreign_key(
            f"{table}_effort_id_fkey",
            table,
            "efforts",
            ["effort_id"],
            ["id"],
            source_schema=S,
            referent_schema=S,
            ondelete="SET NULL",
        )
        op.create_index(
            op.f(f"ix_{S}_{table}_effort_id"), table, ["effort_id"], schema=S
        )

    for table, col in SOFT:
        op.execute(
            f"UPDATE {S}.{table} SET {col} = 'effort' "
            f"WHERE {col} IN ('program', 'project')"
        )
    op.execute(
        f"UPDATE {S}.reviews SET review_type = 'effort' "
        "WHERE review_type IN ('program', 'project')"
    )
    op.execute(f"""
        UPDATE {S}.reviews
           SET entities_reviewed = ARRAY(
               SELECT regexp_replace(r, '^(program|project):', 'effort:')
                 FROM unnest(entities_reviewed) r
           )
         WHERE array_to_string(entities_reviewed, ',') ~ '(program|project):'
    """)
    op.execute(f"""
        UPDATE {S}.efforts
           SET involves = ARRAY(
               SELECT DISTINCT CASE WHEN i IN ('program', 'project') THEN 'effort' ELSE i END
                 FROM unnest(involves) i
           )
         WHERE involves && ARRAY['program', 'project']
    """)

    # Mention tokens, in every prose column but the history.
    op.execute(f"""
        DO $$
        DECLARE r record;
        BEGIN
          FOR r IN
            SELECT table_name, column_name
              FROM information_schema.columns
             WHERE table_schema = '{S}'
               AND data_type = 'text'
               AND table_name NOT IN ('change_log', 'alembic_version')
          LOOP
            EXECUTE format(
              'UPDATE {S}.%I SET %I = regexp_replace(%I, %L, %L, %L) WHERE %I ~ %L',
              r.table_name, r.column_name, r.column_name,
              '\\]\\((program|project):', '](effort:', 'g',
              r.column_name, '\\]\\((program|project):'
            );
          END LOOP;
        END $$;
    """)

    op.drop_table("project_contributors", schema=S)
    op.drop_table("projects", schema=S)
    op.drop_table("programs", schema=S)
    op.execute(SUBTREE)


def downgrade() -> None:
    """Split the tree back into two rungs, for as long as it is only two deep.

    Root efforts become programs and their children become projects. Anything
    deeper has no rung to return to, and is refused rather than flattened —
    flattening would silently re-parent work. Statuses fold back lossily
    (`monitoring` on a child reads `active`, `waiting` on a root reads
    `paused`) because the old vocabularies could not say those things. A soft
    reference already dangling before the upgrade — five were, from deletes on
    2026-08-23 — stays `effort`, since nothing is left to say which rung it was.
    """
    deep = op.get_bind().scalar(
        sa.text(
            f"SELECT count(*) FROM {S}.efforts c JOIN {S}.efforts p "
            "ON c.parent_id = p.id WHERE p.parent_id IS NOT NULL"
        )
    )
    if deep:
        raise RuntimeError(
            f"{deep} efforts are nested more than two deep; refile them before downgrading"
        )

    op.execute(f"DROP FUNCTION IF EXISTS {S}.effort_subtree(uuid, text[])")
    op.create_table(
        "programs",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=True),
        sa.Column("area_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.Text(), server_default="proposed", nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("accountable_owner_id", sa.UUID(), nullable=True),
        sa.Column("responsible_lead_id", sa.UUID(), nullable=True),
        sa.Column("review_frequency", sa.Text(), nullable=True),
        sa.Column("reporting_cadence", sa.Text(), nullable=True),
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_date", sa.Date(), nullable=True),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column(
            "involves", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False
        ),
        sa.ForeignKeyConstraint(["area_id"], [f"{S}.areas.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["accountable_owner_id"], [f"{S}.people.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["responsible_lead_id"], [f"{S}.people.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        schema=S,
    )
    op.create_table(
        "projects",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=True),
        sa.Column("program_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.Text(), server_default="proposed", nullable=False),
        sa.Column("priority", sa.Text(), server_default="medium", nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("accountable_owner_id", sa.UUID(), nullable=True),
        sa.Column("responsible_lead_id", sa.UUID(), nullable=True),
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("review_frequency", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["program_id"], [f"{S}.programs.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["accountable_owner_id"], [f"{S}.people.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["responsible_lead_id"], [f"{S}.people.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        schema=S,
    )
    op.create_table(
        "project_contributors",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("person_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"], [f"{S}.projects.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["person_id"], [f"{S}.people.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("project_id", "person_id"),
        schema=S,
    )
    for table, cols in (
        ("programs", ("accountable_owner_id", "area_id", "responsible_lead_id")),
        ("projects", ("accountable_owner_id", "program_id", "responsible_lead_id")),
    ):
        for col in cols:
            op.create_index(op.f(f"ix_{S}_{table}_{col}"), table, [col], schema=S)

    op.execute(f"""
        INSERT INTO {S}.programs (
            id, name, purpose, area_id, status, start_date, accountable_owner_id,
            responsible_lead_id, review_frequency, created_at, updated_at,
            ended_date, category, involves
        )
        SELECT id, name, purpose, area_id,
               CASE status WHEN 'completed' THEN 'resolved'
                           WHEN 'waiting' THEN 'paused' ELSE status END,
               start_date, accountable_owner_id, responsible_lead_id,
               review_frequency, created_at, updated_at, ended_date, category,
               involves
          FROM {S}.efforts WHERE parent_id IS NULL
    """)
    op.execute(f"""
        INSERT INTO {S}.projects (
            id, name, purpose, program_id, status, priority, start_date,
            target_date, accountable_owner_id, responsible_lead_id, created_at,
            updated_at, review_frequency
        )
        SELECT id, name, purpose, parent_id,
               CASE status WHEN 'monitoring' THEN 'active' ELSE status END,
               priority, start_date, target_date, accountable_owner_id,
               responsible_lead_id, created_at, updated_at, review_frequency
          FROM {S}.efforts WHERE parent_id IS NOT NULL
    """)

    for table, col in SOFT:
        op.execute(f"""
            UPDATE {S}.{table} t
               SET {col} = CASE WHEN e.parent_id IS NULL THEN 'program' ELSE 'project' END
              FROM {S}.efforts e
             WHERE t.{col} = 'effort'
               AND e.id = t.{col.removesuffix("_type")}_id
        """)
    op.execute(f"""
        UPDATE {S}.reviews
           SET entities_reviewed = ARRAY(
               SELECT CASE WHEN r LIKE 'effort:%' THEN
                   (SELECT CASE WHEN e.parent_id IS NULL THEN 'program:' ELSE 'project:' END
                      FROM {S}.efforts e WHERE e.id::text = substr(r, 8))
                   || substr(r, 8)
               ELSE r END
                 FROM unnest(entities_reviewed) r
           )
         WHERE array_to_string(entities_reviewed, ',') ~ 'effort:'
    """)
    # Roots back to `program:` by id first, then whatever is left is a child.
    op.execute(f"""
        DO $$
        DECLARE r record; e record;
        BEGIN
          FOR r IN
            SELECT table_name, column_name
              FROM information_schema.columns
             WHERE table_schema = '{S}' AND data_type = 'text'
               AND table_name NOT IN ('change_log', 'alembic_version')
          LOOP
            FOR e IN SELECT id FROM {S}.efforts WHERE parent_id IS NULL LOOP
              EXECUTE format(
                'UPDATE {S}.%I SET %I = replace(%I, %L, %L) WHERE strpos(%I, %L) > 0',
                r.table_name, r.column_name, r.column_name,
                '](effort:' || e.id, '](program:' || e.id,
                r.column_name, '](effort:' || e.id
              );
            END LOOP;
            EXECUTE format(
              'UPDATE {S}.%I SET %I = replace(%I, %L, %L) WHERE strpos(%I, %L) > 0',
              r.table_name, r.column_name, r.column_name,
              '](effort:', '](project:',
              r.column_name, '](effort:'
            );
          END LOOP;
        END $$;
    """)

    for table in FKS:
        op.drop_constraint(
            f"{table}_effort_id_fkey", table, schema=S, type_="foreignkey"
        )
        op.drop_index(f"ix_{S}_{table}_effort_id", table_name=table, schema=S)
        op.alter_column(table, "effort_id", new_column_name="program_id", schema=S)
        op.create_foreign_key(
            f"{table}_program_id_fkey",
            table,
            "programs",
            ["program_id"],
            ["id"],
            source_schema=S,
            referent_schema=S,
            ondelete="SET NULL",
        )
        op.create_index(
            op.f(f"ix_{S}_{table}_program_id"), table, ["program_id"], schema=S
        )

    op.drop_table("efforts", schema=S)
