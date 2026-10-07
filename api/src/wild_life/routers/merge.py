"""Generic entity merge: repoint every reference from a loser onto a survivor.

Handles the three ways an entity id is referenced:
  1. hard FK columns (discovered generically from SQLAlchemy metadata),
  2. soft-polymorphic (entity_type, entity_id) links (hardcoded list; change_log
     is intentionally excluded — it's append-only and stores plural table names),
  3. `[@Label](type:uuid)` tokens inside note bodies (text replace).
Composite-PK join tables are de-duplicated before repointing to avoid unique
violations. Then the survivor's empty fields are filled from the loser and the
loser is deleted — all in one transaction.
"""

import json
from datetime import date
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import UniqueConstraint, delete, func, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.config import settings
from wild_life.db.base import Base
from wild_life.db.session import get_session
from wild_life.models import (
    Allergy,
    Area,
    InsurancePlan,
    Location,
    Medication,
    Metric,
    MetricGroup,
    Moment,
    NotDuplicate,
    Organization,
    Outcome,
    Person,
    Dependency,
    Effort,
    Protocol,
    Review,
    Routine,
    Task,
)
from wild_life.schemas.common import EntityType

router = APIRouter(prefix="/merge", tags=["merge"])

# Singular EntityType string -> model class.
# The types a merge can actually take. Narrower than `EntityType` on purpose:
# `Record` offers the Merge button for every registered object, which meant it
# was offered for `moment` and `metric_group` where the API answers 400 — and,
# until the dialog learned to show an error, said nothing at all. Naming the set
# in the request schema puts it in the generated client, so the call site stops
# compiling rather than the button stops working. `TestMergeableTypesAreTheOnes
# ThatMerge` binds this to the map below.
MergeableType = Literal[
    "person",
    "organization",
    "location",
    "area",
    "effort",
    "task",
    "routine",
    "outcome",
    "metric",
    "review",
    "medication",
    "protocol",
    "insurance_plan",
    "allergy",
]

TYPE_TO_MODEL: dict[str, type[Any]] = {
    "person": Person,
    "organization": Organization,
    "location": Location,
    "area": Area,
    "effort": Effort,
    "task": Task,
    "routine": Routine,
    "outcome": Outcome,
    "metric": Metric,
    "review": Review,
    "medication": Medication,
    "protocol": Protocol,
    "insurance_plan": InsurancePlan,
    "allergy": Allergy,
}

# Catalog/identity types where a shared name means a likely duplicate (for the
# duplicates finder). Content types (note/task/event/resource/health_event)
# legitimately repeat titles, so they're excluded from auto-suggestion. Column
# holds the human label per type.
NAME_COL: dict[str, str] = {
    "person": "name",
    "organization": "name",
    "location": "name",
    "area": "name",
    "effort": "name",
    "routine": "name",
    "outcome": "statement",
    "metric": "name",
    "medication": "name",
    "protocol": "name",
    "insurance_plan": "name",
    "allergy": "substance",
}

# Soft-poly (table, type_col, id_col) — NOT FKs. change_log deliberately omitted.
SOFT_POLY = [
    # Moments. Everything a merge has to carry now lives here: a moment's
    # subject, the people who were there, the place it happened, and what it
    # merely named are all one soft-poly edge. Its absence was a live defect —
    # merging two people repointed their commitments and left every moment they
    # were involved in pointing at the row that was about to be deleted.
    (Base.metadata.tables["wild_life.moment_links"], "entity_type", "entity_id"),
    # The same edge on the rule side, and it was missed when the moment side was
    # added. `rule_links` is "deliberately the same shape" per its own docstring,
    # and `routers/occurrences.py` copies a rule's links onto every moment it
    # generates — so a merge that skipped it left the deleted row named by the
    # rule *and propagated that name forward* into moments created afterwards.
    (Base.metadata.tables["wild_life.rule_links"], "entity_type", "entity_id"),
    # An outcome's root is soft-poly like the rest, so a merge has to carry it —
    # otherwise combining two rows silently drops what they claimed must be true.
    (Outcome.__table__, "entity_type", "entity_id"),
    # Same for what a metric measures, since it stopped being an FK triple.
    (Metric.__table__, "entity_type", "entity_id"),
    (
        Base.metadata.tables["wild_life.entity_links"],
        "target_type",
        "target_id",
    ),
    (
        Base.metadata.tables["wild_life.entity_links"],
        "source_type",
        "source_id",
    ),
    # Neither of these can hold a person, so they are silent on S24 — but the
    # Merge button is offered for every registered type, and merging two projects
    # left up to 471 tasks pointing at the deleted one. A stranded `scope_id` does
    # not error; the tasks simply stop appearing in any scope view.
    (Task.__table__, "scope_type", "scope_id"),
    (MetricGroup.__table__, "entity_type", "entity_id"),
    # What a task waits on, at both ends. Merging two tasks that left an edge on
    # the loser would have the survivor waiting on nothing, or nothing waiting
    # on it.
    (Dependency.__table__, "dependent_type", "dependent_id"),
    (Dependency.__table__, "blocker_type", "blocker_id"),
]

SKIP_FIELDS = {"id", "created_at", "updated_at"}
# Columns that say *where* a row sits rather than what it is. Filling one from
# the loser moves the survivor: an effort that took its child's `parent_id`
# would hold both an area and a parent — refused by the one-parent CHECK — or
# be filed under itself. The survivor keeps its own place.
PLACEMENT_FIELDS: dict[str, set[str]] = {"effort": {"area_id", "parent_id", "position"}}
# Prose the survivor should end up with both halves of, rather than whichever
# side happened to be non-empty. Named explicitly: a column called `notes` used
# to stand in for "this is prose", and no column is called that any more.
APPEND_FIELDS = {
    "purpose",
    "description",
    "adjustments",
    "rationale",
    "scale",
    "context",
    "reaction",
    "instructions",
}


def _union(survivor_value: Any, loser_value: Any) -> list:
    """Both sides' entries, survivor's first, without duplicates.

    Entries are dicts (an email is `{"label": …, "value": …}`) so they are not
    hashable; identity is the canonical JSON of the entry, which makes the
    de-dup exact rather than clever. Order is preserved because the first entry
    of a list is the one every surface shows.
    """
    seen: set[str] = set()
    out: list = []
    for entry in list(survivor_value or []) + list(loser_value or []):
        key = json.dumps(entry, sort_keys=True, default=str)
        if key in seen:
            continue
        seen.add(key)
        out.append(entry)
    return out


def _fk_sites(target_table: Any) -> list[tuple[Any, Any]]:
    """Every (table, column) with a FK pointing at target_table."""
    sites = []
    for tbl in Base.metadata.tables.values():
        for fk in tbl.foreign_keys:
            if fk.column.table is target_table:
                sites.append((tbl, fk.parent))
    return sites


async def _count(
    session: AsyncSession, table: Any, col: Any, loser: UUID, extra
) -> int:
    stmt = select(func.count()).select_from(table).where(col == loser, *extra)
    return int((await session.execute(stmt)).scalar_one())


def _uniqueness_containing(table, col) -> list[list[Any]]:
    """Every column set that must stay unique and includes ``col``.

    Asking only about composite primary keys was right for ``entity_links``,
    whose PK genuinely is the five-column edge tuple, and wrong the moment
    ``moment_links`` replaced it: that table keeps a surrogate ``id`` PK and
    holds the same uniqueness as a ``UniqueConstraint`` (its docstring says so).
    So the de-dup never fired, the repoint violated ``uq_moment_links_edge``, and
    merging two people who had ever stood on the same moment in the same role —
    the ordinary case, since an import that creates both links both — rolled the
    whole transaction back. 674 person pairs collide today.

    Reading uniqueness off the metadata rather than naming the tables means the
    next constraint is covered by the same code that covers this one.
    """
    sets: list[list[Any]] = []
    pk = list(table.primary_key.columns)
    if len(pk) > 1 and col.name in {c.name for c in pk}:
        sets.append([c for c in pk if c.name != col.name])
    for con in table.constraints:
        if isinstance(con, UniqueConstraint) and col.name in {
            c.name for c in con.columns
        }:
            others = [c for c in con.columns if c.name != col.name]
            if others:
                sets.append(others)
    # Uniqueness declared as an index rather than a constraint counts the same;
    # `moments.uq_moments_source_ref` is written that way.
    for idx in table.indexes:
        if idx.unique and col.name in {c.name for c in idx.columns}:
            others = [c for c in idx.columns if c.name != col.name]
            if others:
                sets.append(others)
    return sets


async def _repoint(session, table, col, loser: UUID, survivor: UUID, extra) -> int:
    """De-dup against every uniqueness, then repoint col loser->survivor.

    Returns the rows the loser held — which is what the preview counts, whether
    a given row moves or is dropped as a duplicate of one the survivor already
    has.
    """
    n = await _count(session, table, col, loser, extra)
    if n == 0:
        return 0
    for others in _uniqueness_containing(table, col):
        surv = select(*others).where(col == survivor, *extra)
        await session.execute(
            delete(table).where(col == loser, *extra, tuple_(*others).in_(surv))
        )
    await session.execute(
        update(table).where(col == loser, *extra).values({col.name: survivor})
    )
    return n


class MergeRequest(BaseModel):
    type: MergeableType
    survivor_id: UUID
    loser_id: UUID
    fill_fields: bool = True


def _model_for(type_: str) -> type[Any]:
    model = TYPE_TO_MODEL.get(type_)
    if model is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=f"Cannot merge type {type_!r}"
        )
    return model


async def _sites(model: type[Any]) -> tuple[list, list]:
    target = model.__table__
    fk = _fk_sites(target)  # [(table, col)]
    soft = [(t, t.c[tc], t.c[ic]) for (t, tc, ic) in SOFT_POLY]
    return fk, soft


def _keep_the_principal(req: "MergeRequest") -> None:
    """The principal is never the one merged away.

    Everything unassigned defaults to them (`models.owners`), by id; merging
    their record into a duplicate would leave that id naming a deleted person.
    Merging the duplicate into them does the same work and keeps it.
    """
    if req.type == "person" and req.loser_id == settings.self_person_id:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="this is you — merge the other record into yours instead",
        )


@router.post("/preview", operation_id="merge_preview")
async def merge_preview(
    req: MergeRequest, session: AsyncSession = Depends(get_session)
) -> dict:
    """Count references that a merge would repoint, without mutating anything."""
    model = _model_for(req.type)
    if req.survivor_id == req.loser_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Same entity")
    _keep_the_principal(req)
    counts: dict[str, int] = {}
    total = 0
    fk, soft = await _sites(model)
    for tbl, col in fk:
        c = await _count(session, tbl, col, req.loser_id, [])
        if c:
            counts[f"{tbl.name}.{col.name}"] = c
            total += c
    for tbl, tcol, icol in soft:
        c = await _count(session, tbl, icol, req.loser_id, [tcol == req.type])
        if c:
            counts[f"{tbl.name}.{icol.name}"] = c
            total += c
    body_tok = f"{req.type}:{req.loser_id}"
    nb = int(
        (
            await session.execute(
                select(func.count())
                .select_from(Moment.__table__)
                .where(Moment.__table__.c.body.like(f"%{body_tok}%"))
            )
        ).scalar_one()
    )
    return {"total_references": total, "by_site": counts, "note_bodies": nb}


@router.post("", operation_id="merge_entities")
async def merge_entities(
    req: MergeRequest, session: AsyncSession = Depends(get_session)
) -> dict:
    """Merge loser into survivor: repoint all references, fill fields, delete loser."""
    model = _model_for(req.type)
    if req.survivor_id == req.loser_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Same entity")
    _keep_the_principal(req)
    survivor = await session.get(model, req.survivor_id)
    loser = await session.get(model, req.loser_id)
    if survivor is None or loser is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail="Survivor or loser not found"
        )

    # Folding a child into its parent is the merge efforts most need (S51: two
    # stand-in children made only so a program could hold tasks). The other
    # direction cannot work: repointing the loser's children would file the
    # survivor under itself. Said plainly instead of failing on a constraint.
    if req.type == "effort":
        cur = survivor.parent_id
        seen: set[UUID] = set()
        while cur is not None and cur not in seen:
            if cur == loser.id:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="merge the inner effort into the outer one, not the reverse",
                )
            seen.add(cur)
            cur = await session.scalar(select(Effort.parent_id).where(Effort.id == cur))

    repointed: dict[str, int] = {}
    fk, soft = await _sites(model)
    for tbl, col in fk:
        moved = await _repoint(session, tbl, col, req.loser_id, req.survivor_id, [])
        if moved:
            repointed[f"{tbl.name}.{col.name}"] = moved
    for tbl, tcol, icol in soft:
        moved = await _repoint(
            session, tbl, icol, req.loser_id, req.survivor_id, [tcol == req.type]
        )
        if moved:
            repointed[f"{tbl.name}.{icol.name}"] = moved

    # Mention tokens inside prose: `type:loser` -> `type:survivor`. A mention is
    # stored twice on purpose — as a link, and as a markdown target inside the
    # body — so repointing the link alone leaves the sentence pointing at a
    # person who no longer exists.
    old, new = f"{req.type}:{req.loser_id}", f"{req.type}:{req.survivor_id}"
    body_res = await session.execute(
        update(Moment.__table__)
        .where(Moment.__table__.c.body.like(f"%{old}%"))
        .values(body=func.replace(Moment.__table__.c.body, old, new))
    )
    note_bodies = body_res.rowcount or 0

    # field merge: fill survivor blanks from loser, and append rather than
    # discard where both sides hold prose — losing half of what someone wrote is
    # worse than a duplicated paragraph they can edit down.
    if req.fill_fields:
        for c in model.__table__.columns:
            if c.name in SKIP_FIELDS or c.name in PLACEMENT_FIELDS.get(req.type, ()):
                continue
            sv, lv = getattr(survivor, c.name, None), getattr(loser, c.name, None)
            if c.name in APPEND_FIELDS:
                if lv:
                    setattr(survivor, c.name, f"{sv}\n\n{lv}" if sv else lv)
                continue
            # A list column holds a *set* of contact methods, not one fact, so
            # fill-only silently dropped the loser's. Merging two people months
            # apart is precisely the case where the second record carries the
            # address you added later — and `attendee_responses` keys on email,
            # so discarding it destroys the only bridge from past RSVPs to the
            # survivor.
            if isinstance(sv, list) or isinstance(lv, list):
                setattr(survivor, c.name, _union(sv, lv))
                continue
            if sv is None or sv == "" or sv == {}:
                if lv not in (None, "", [], {}):
                    setattr(survivor, c.name, lv)

        # The loser's name is the string you will type next time you look for
        # them, and the merge was deleting it — so "Dave Smith" folded into
        # "David Smith" left nothing matching "Dave", and the next search made a
        # third record. Kept as the nickname when there is room for it, which is
        # a field both `/search` and the People page already match on.
        if "nickname" in model.__table__.columns and NAME_COL.get(req.type):
            keep_name = getattr(survivor, NAME_COL[req.type], None)
            lost_name = getattr(loser, NAME_COL[req.type], None)
            if (
                lost_name
                and lost_name != keep_name
                and not getattr(survivor, "nickname", None)
            ):
                survivor.nickname = lost_name

    await session.flush()
    await session.delete(loser)
    await session.flush()

    return {
        "survivor_id": str(req.survivor_id),
        "deleted": str(req.loser_id),
        "repointed": repointed,
        "note_bodies": note_bodies,
    }


async def _same_series_only(
    session: AsyncSession, groups: dict[str, list]
) -> dict[str, list]:
    """Split same-named rules into those that could actually be one series twice.

    A recurring series edited "this and following" is stored as consecutive
    rules — the calendar ends the old one the day before and starts a new one,
    which is what every client does and what we do too. They share a name and
    are not duplicates; neither is a Tuesday series beside a Thursday one. Two
    rules are a duplicate only when they recur the same way *and* their windows
    overlap — the same series imported twice. "Therapy with Caleb" was six
    back-to-back pieces flagged as one group (2026-10-02).
    """
    ids = [m["id"] for members in groups.values() if len(members) > 1 for m in members]
    if not ids:
        return groups
    rules = {
        str(r.id): r
        for r in (
            await session.execute(select(Routine).where(Routine.id.in_(ids)))
        ).scalars()
    }

    def cadence(r: Routine) -> tuple:
        return (
            r.kind,
            tuple(r.timing or []),
            tuple(sorted(r.days_of_week or [])),
            r.interval_days,
            tuple(sorted(r.months or [])),
            r.day_of_month,
            r.week_of_month,
        )

    def overlap(a: Routine, b: Routine) -> bool:
        a_end, b_end = a.end_date or date.max, b.end_date or date.max
        a_start, b_start = a.start_date or date.min, b.start_date or date.min
        return a_start <= b_end and b_start <= a_end

    out: dict[str, list] = {}
    for key, members in groups.items():
        if len(members) < 2:
            continue
        # Connected components of "same cadence and overlapping", so a chain of
        # three copies is one group rather than three pairs.
        parent = {m["id"]: m["id"] for m in members}

        def find(x: str) -> str:
            while parent[x] != x:
                x = parent[x]
            return x

        for i, a in enumerate(members):
            for b in members[i + 1 :]:
                ra, rb = rules.get(a["id"]), rules.get(b["id"])
                if ra and rb and cadence(ra) == cadence(rb) and overlap(ra, rb):
                    parent[find(a["id"])] = find(b["id"])
        clusters: dict[str, list] = {}
        for m in members:
            clusters.setdefault(find(m["id"]), []).append(m)
        for root, cluster in clusters.items():
            if len(cluster) > 1:
                out[f"{key}:{root}"] = cluster
    return out


def _without_answered(
    groups: dict[str, list], answered: set[tuple[str, str]]
) -> dict[str, list]:
    """Split each group along the pairs you said are not duplicates.

    What is left is the connected pieces of "not yet answered" — so dismissing a
    group removes it, and a third record that later joins it brings back only
    the pairs that are still open.
    """
    if not answered:
        return groups
    out: dict[str, list] = {}
    for key, members in groups.items():
        parent = {m["id"]: m["id"] for m in members}

        def find(x: str) -> str:
            while parent[x] != x:
                x = parent[x]
            return x

        for i, a in enumerate(members):
            for b in members[i + 1 :]:
                pair = tuple(sorted((a["id"], b["id"])))
                if a["id"] != b["id"] and pair not in answered:
                    parent[find(a["id"])] = find(b["id"])
        pieces: dict[str, list] = {}
        for m in members:
            pieces.setdefault(find(m["id"]), []).append(m)
        for root, piece in pieces.items():
            if len({m["id"] for m in piece}) > 1:
                out[f"{key}:{root}"] = piece
    return out


class NotDuplicates(BaseModel):
    type: MergeableType
    ids: list[UUID]


@router.post("/not-duplicates", status_code=204, operation_id="merge_not_duplicates")
async def not_duplicates(
    req: NotDuplicates, session: AsyncSession = Depends(get_session)
) -> None:
    """Say these records are distinct, so the finder stops proposing them.

    Every pair among `ids` is recorded, so dismissing a group of three clears all
    of it. Idempotent.
    """
    ids = sorted({str(i) for i in req.ids})
    if len(ids) < 2:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, detail="name two or more"
        )
    rows = [
        {"entity_type": req.type, "a_id": UUID(a), "b_id": UUID(b)}
        for i, a in enumerate(ids)
        for b in ids[i + 1 :]
    ]
    await session.execute(pg_insert(NotDuplicate).values(rows).on_conflict_do_nothing())


@router.get("/duplicates", operation_id="merge_duplicates")
async def duplicates(
    type: EntityType | None = None, session: AsyncSession = Depends(get_session)
) -> list[dict]:
    """Groups of entities that share a normalized name, per type (candidates to merge)."""

    def normkey(s: str) -> str:
        return "".join(ch for ch in (s or "").lower() if ch.isalnum())

    types = [type] if type else list(NAME_COL.keys())
    answered: dict[str, set[tuple[str, str]]] = {}
    for nd in (await session.execute(select(NotDuplicate))).scalars():
        answered.setdefault(nd.entity_type, set()).add((str(nd.a_id), str(nd.b_id)))
    out = []
    for t in types:
        model = TYPE_TO_MODEL.get(t)
        col = NAME_COL.get(t)
        if model is None or col is None:
            continue
        rows = (
            await session.execute(select(model.__table__.c.id, model.__table__.c[col]))
        ).all()
        groups: dict[str, list] = {}
        for rid, name in rows:
            if not name:
                continue
            groups.setdefault(normkey(name), []).append({"id": str(rid), "name": name})
        # A duplicate that differs by a character is invisible to an exact
        # name match, and that is the shape S24 describes — two records made
        # months apart, one of them "Dave". Contact methods are already
        # normalised centrally (phones to E.164), so a shared one is an exact
        # join and a far stronger signal than a name: two people do not share
        # a mobile number. Live, the name check finds 0 person groups against
        # 315 people while one real pair shares a phone.
        if t == "person":
            for field in ("emails", "phones"):
                col = model.__table__.c[field]
                for rid, name, entries in (
                    await session.execute(
                        select(
                            model.__table__.c.id, model.__table__.c[NAME_COL[t]], col
                        )
                    )
                ).all():
                    for entry in entries or []:
                        value = (
                            (entry or {}).get("value")
                            if isinstance(entry, dict)
                            else entry
                        )
                        if not value:
                            continue
                        groups.setdefault(
                            f"{field}:{str(value).strip().lower()}", []
                        ).append({"id": str(rid), "name": name})

        if t == "routine":
            groups = await _same_series_only(session, groups)
        groups = _without_answered(groups, answered.get(t, set()))

        seen_groups: set[tuple[str, ...]] = set()
        for members in groups.values():
            if len(members) < 2:
                continue
            # One pair can be found by name *and* by phone; report it once.
            ids = tuple(sorted({m["id"] for m in members}))
            if len(ids) < 2 or ids in seen_groups:
                continue
            seen_groups.add(ids)
            unique = {m["id"]: m for m in members}
            out.append({"type": t, "members": list(unique.values())})
    return out
