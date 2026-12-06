"""Generic, expressive query layer for list endpoints.

Parses ``field__op=value`` query params against a model's real columns and applies
filters / full-text (``q=``) / tag / sort to a SQLAlchemy Select. Also holds the
per-entity searchable-text registry used by ``q=`` and the global ``/search``.

Design: unknown params are ignored (so bespoke per-endpoint params coexist), and
nothing is applied when no query params are present — existing full-list behaviour
is unchanged.
"""

from __future__ import annotations

import re
import uuid as uuidmod
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    Integer,
    Numeric,
    String,
    Text,
    and_,
    cast,
    func,
    or_,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import Select

from wild_life.models import (
    Allergy,
    Area,
    InsurancePlan,
    Location,
    Medication,
    Metric,
    MetricGroup,
    Moment,
    Organization,
    Outcome,
    Person,
    Effort,
    Protocol,
    Review,
    Routine,
    Task,
)

# Singular EntityType string -> model.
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
    "metric_group": MetricGroup,
    "moment": Moment,
    "review": Review,
    "medication": Medication,
    "protocol": Protocol,
    "insurance_plan": InsurancePlan,
    "allergy": Allergy,
}
MODEL_TO_TYPE: dict[type[Any], str] = {m: t for t, m in TYPE_TO_MODEL.items()}

# Per type: (label column, curated text columns searched by ``q=`` / global search).
# Curated on purpose — opaque fields (patient_id, rx_bin, …) are excluded.
SEARCH_FIELDS: dict[str, tuple[str, list[str]]] = {
    "moment": ("title", ["title", "body"]),
    "person": (
        "name",
        ["name", "nickname", "relationship", "role", "job_title", "specialty"],
    ),
    "organization": ("name", ["name", "org_type", "industry", "description"]),
    "location": (
        "name",
        [
            "name",
            "street",
            "unit",
            "city",
            "region",
            "postcode",
            "country",
            "description",
        ],
    ),
    "area": ("name", ["name", "purpose"]),
    # No `next_action`: it is the title of a task this effort already holds, so
    # searching it would return the effort as a second hit for text the task
    # itself answers with.
    "effort": ("name", ["name", "purpose"]),
    "task": ("title", ["title", "description"]),
    "routine": ("name", ["name", "rationale"]),
    "outcome": ("statement", ["statement", "description"]),
    "metric": ("name", ["name", "unit", "data_source", "scale"]),
    "metric_group": ("name", ["name", "description"]),
    "medication": ("name", ["name", "brand", "reason", "instructions", "adjustments"]),
    "protocol": ("name", ["name", "purpose", "adjustments"]),
    "insurance_plan": ("name", ["name", "network", "member_id"]),
    "allergy": ("substance", ["substance", "reaction"]),
    "review": (
        "review_type",
        ["observations", "decisions", "risks", "follow_up_actions"],
    ),
}

_OPS = {
    "eq",
    "ne",
    "in",
    "nin",
    "gt",
    "gte",
    "lt",
    "lte",
    "between",
    "isnull",
    "contains",
    "startswith",
}
_RESERVED = {"q", "sort", "limit", "offset"}


def _coerce(col: Any, val: str) -> Any:
    t = col.type
    try:
        if isinstance(t, UUID):
            return uuidmod.UUID(val)
        if isinstance(t, DateTime):
            return datetime.fromisoformat(val)
        if isinstance(t, Date):
            return date.fromisoformat(val)
        if isinstance(t, Integer):
            return int(val)
        if isinstance(t, (Float, Numeric)):
            return float(val)
        if isinstance(t, Boolean):
            return val.lower() in {"true", "1", "yes", "on"}
        return val
    except (ValueError, TypeError) as e:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Bad value for {col.name}: {val!r}",
        ) from e


def _int(val: str, lo: int, hi: int | None) -> int:
    try:
        n = int(val)
    except ValueError as e:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Bad int"
        ) from e
    n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def _clause(col: Any, op: str, raw: str) -> Any:
    if op == "isnull":
        return col.is_(None) if raw.lower() in {"true", "1", "yes"} else col.isnot(None)
    if op in ("in", "nin"):
        vals = [_coerce(col, v) for v in raw.split(",") if v != ""]
        return col.in_(vals) if op == "in" else col.notin_(vals)
    if op == "between":
        parts = raw.split(",", 1)
        a, b = parts[0], (parts[1] if len(parts) > 1 else "")
        return col.between(_coerce(col, a), _coerce(col, b))
    if op == "contains":
        return col.ilike(f"%{raw}%")
    if op == "startswith":
        return col.ilike(f"{raw}%")
    v = _coerce(col, raw)
    # SQLAlchemy forbids ==/!= against a boolean/None singleton — use IS / IS NOT.
    if op in ("eq", "ne") and (v is None or isinstance(v, bool)):
        return col.is_(v) if op == "eq" else col.isnot(v)
    return {
        "eq": col == v,
        "ne": col != v,
        "gt": col > v,
        "gte": col >= v,
        "lt": col < v,
        "lte": col <= v,
    }[op]


def q_clause(model: type[Any], q: str) -> Any | None:
    """OR-ILIKE over a model's registered (or fallback text) columns."""
    cols = model.__table__.columns
    type_ = MODEL_TO_TYPE.get(model)
    names = SEARCH_FIELDS.get(type_, (None, []))[1] if type_ else []
    if not names:
        names = [c.name for c in cols if isinstance(c.type, (String, Text))]
    ors = [cols[n].ilike(f"%{q}%") for n in names if n in cols]
    return or_(*ors) if ors else None


_ID_CHARS = re.compile(r"^[0-9a-f-]+$", re.IGNORECASE)


def id_prefix(q: str) -> str | None:
    """``q`` read as a bare-hex id prefix, or None if it doesn't plausibly name one.

    Guards the id-aware search lane below: a query has to be hex-and-dashes and
    long enough that an ordinary word ("cab", "face") doesn't get read as
    naming a row. A full id is 32 hex characters, so 6 is a prefix, not a word.
    """
    stripped = q.strip().replace("-", "")
    if len(stripped) < 6 or not _ID_CHARS.match(stripped):
        return None
    return stripped.lower()


def id_clause(model: type[Any], q: str) -> Any | None:
    """Prefix match against this model's own ``id`` — the id-*owner* lane.

    Separate from ``q_clause``'s body-text search, which matches an id that
    merely appears in another row's text (e.g. a note mentioning it). An id
    lives on exactly one row, so a match here names the owner.
    """
    prefix = id_prefix(q)
    if prefix is None:
        return None
    cols = model.__table__.columns
    bare_id = func.replace(cast(cols["id"], String), "-", "")
    return bare_id.ilike(f"{prefix}%")


def apply_query(
    stmt: Select,
    model: type[Any],
    params: Mapping[str, str],
    handled: frozenset[str] = frozenset(),
) -> tuple[Select, int | None, int | None]:
    """Apply field filters / q / tag / sort. Returns (stmt, limit, offset);
    limit/offset are parsed but NOT applied so the caller can also count.

    ``handled`` names params the caller has already turned into a clause of its
    own. Without it a route that widens a filter — ``?area_id=`` on tasks, which
    reaches through every effort in the area — would have its clause
    ANDed with the plain column match this applies, and the two together answer
    with only the rows filed at that exact level.
    """
    cols = model.__table__.columns
    clauses: list[Any] = []
    sort = None
    limit = offset = None

    for key, raw in params.items():
        if key in handled:
            continue
        if key == "sort":
            sort = raw
            continue
        if key == "limit":
            limit = _int(raw, 1, 500)
            continue
        if key == "offset":
            offset = _int(raw, 0, None)
            continue
        if key in _RESERVED:
            continue
        field, _, op = key.partition("__")
        col = cols.get(field)
        if col is None:
            continue  # unknown / bespoke param -> ignore
        op = op or "eq"
        if op not in _OPS:
            continue
        clauses.append(_clause(col, op, raw))

    q = params.get("q")
    if q:
        c = q_clause(model, q)
        if c is not None:
            clauses.append(c)

    if "tags" in cols:
        if params.get("tag"):
            clauses.append(cols["tags"].contains([params["tag"]]))
        if params.get("tag__all"):
            clauses.append(cols["tags"].contains(params["tag__all"].split(",")))
        if params.get("tag__any"):
            clauses.append(
                or_(
                    *[cols["tags"].contains([v]) for v in params["tag__any"].split(",")]
                )
            )

    if clauses:
        stmt = stmt.where(and_(*clauses))

    if sort:
        stmt = stmt.order_by(None)
        for part in sort.split(","):
            part = part.strip()
            desc = part.startswith("-")
            name = part[1:] if desc else part
            col = cols.get(name)
            if col is not None:
                stmt = stmt.order_by(col.desc() if desc else col.asc())

    return stmt, limit, offset
