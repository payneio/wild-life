"""decisions become observations

Decision records were a table beside the timeline holding what the timeline
already holds: an occurrence — "on this day we chose X, because Y". Paul
retired them on 2026-10-02 as adding no value to Wild Life; the eight there
were (all CSTF governance, 2023–24) are kept as what they were, observations on
the effort they were about, carrying the question, the choice, the options and
the reasoning in prose. The `decision` moment kind goes with the table: nothing
writes it any more, and a kind with no writer cannot be told apart from one
that is merely unused.

Mentions of a decision in prose keep their label and lose the link; links to
one are removed, since nothing is left at the other end.

Revision ID: 714697f10390
Revises: 155d1bcdf234
Create Date: 2026-10-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "714697f10390"
down_revision: str | None = "155d1bcdf234"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def upgrade() -> None:
    # The finish moment each decision wrote becomes the record of it: its body
    # gains the fields, its subject becomes what the decision was about.
    op.execute(f"""
        UPDATE {S}.moments m
           SET kind = 'observation',
               source = 'imported',
               source_ref = NULL,
               title = d.question,
               body = concat_ws(E'\n\n',
                   CASE WHEN d.decision IS NOT NULL THEN 'Decided: ' || d.decision END,
                   CASE WHEN d.options_considered IS NOT NULL
                        THEN 'Options considered: ' || d.options_considered END,
                   CASE WHEN d.rationale IS NOT NULL THEN 'Why: ' || d.rationale END,
                   CASE WHEN d.assumptions IS NOT NULL
                        THEN 'Assuming: ' || d.assumptions END,
                   NULLIF(m.body, ''))
          FROM {S}.decisions d
         WHERE m.source_ref = 'decision:' || d.id || '\\:decision'
    """)
    op.execute(f"""
        UPDATE {S}.moment_links l
           SET entity_type = d.entity_type, entity_id = d.entity_id
          FROM {S}.decisions d
         WHERE l.entity_type = 'decision' AND l.entity_id = d.id
           AND l.role = 'subject' AND d.entity_type IS NOT NULL
    """)
    # A decision never decided wrote no moment; give it one, so nothing is lost.
    op.execute(f"""
        WITH made AS (
            INSERT INTO {S}.moments (kind, source, title, body, started_at, all_day)
            SELECT 'observation', 'imported', d.question,
                   concat_ws(E'\n\n',
                       CASE WHEN d.options_considered IS NOT NULL
                            THEN 'Options considered: ' || d.options_considered END,
                       CASE WHEN d.rationale IS NOT NULL THEN 'Why: ' || d.rationale END,
                       CASE WHEN d.assumptions IS NOT NULL
                            THEN 'Assuming: ' || d.assumptions END),
                   d.created_at, false
              FROM {S}.decisions d
             WHERE NOT EXISTS (
                 SELECT 1 FROM {S}.moments m
                  WHERE m.title = d.question AND m.kind = 'observation'
                    AND m.source = 'imported')
            RETURNING id, title
        )
        INSERT INTO {S}.moment_links (moment_id, role, entity_type, entity_id)
        SELECT made.id, 'subject', d.entity_type, d.entity_id
          FROM made JOIN {S}.decisions d ON d.question = made.title
         WHERE d.entity_type IS NOT NULL
    """)
    for table, col in (
        ("moment_links", "entity_type"),
        ("rule_links", "entity_type"),
        ("entity_links", "source_type"),
        ("entity_links", "target_type"),
    ):
        op.execute(f"DELETE FROM {S}.{table} WHERE {col} = 'decision'")
    op.execute(
        f"UPDATE {S}.moments SET body = regexp_replace(body, "
        r"'\[@([^\]]+)\]\(decision:[0-9a-fA-F-]+\)', '@\1', 'g') "
        r"WHERE body ~ '\]\(decision:'"
    )
    op.drop_table("decisions", schema=S)


def downgrade() -> None:
    raise RuntimeError(
        "decision records were retired on purpose; restore the table from the "
        "pre-migration dump in ~/wild-life-backups if it is wanted back"
    )
