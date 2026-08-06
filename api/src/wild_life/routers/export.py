"""Bulk data export — the user's whole dataset, out in one call.

Disk-level backup of the Postgres data dir is an operational concern handled
outside the app. This is the *product* half of durability: a single authenticated
request that hands the owner everything the `wild_life` schema holds, as JSON, so
the data is portable — readable, diff-able, and re-loadable — without shell access
to the database.

It is deliberately generic. Rather than serialise a curated list of entities
(which rots the moment a table is added), it reflects every table in the schema
and dumps each row. A new table appears in the export the day it exists, with no
edit here. Owner-only: a worker credential holds a scoped view of the graph and
must never be able to siphon the whole store.
"""

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.config import DB_SCHEMA
from wild_life.db.base import Base
from wild_life.db.session import get_session
from wild_life.identity import Identity, require_owner

router = APIRouter(tags=["export"])


def _ordered_tables() -> list[Any]:
    """Every mapped table, parents before children.

    `Base.metadata.sorted_tables` is a topological sort over foreign keys, so a
    consumer replaying the dump inserts a row only after the rows it references.
    Soft-polymorphic references (entity_type/entity_id) carry no FK and so do not
    constrain the order — they resolve by id regardless of insert sequence.
    """
    return list(Base.metadata.sorted_tables)


def _jsonable(value: Any) -> Any:
    """Coerce a database value into something `json` can render.

    datetimes → ISO 8601, everything with a sensible `str` (UUID, Decimal,
    date, Enum) → its string. Primitives, None, and JSON columns (dict/list)
    pass through untouched so structured columns stay structured.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        return value
    return str(value)


async def _stream_export(session: AsyncSession):
    """Yield the export as a single JSON object, one table at a time.

    Streamed rather than built in memory: a life's worth of moments and location
    pings should not have to fit in RAM twice to leave the box.
    """
    header = (
        '{"schema": "%s", "exported_at": "%s", "format": "wild-life/export@1", "tables": {'
        % (DB_SCHEMA, datetime.now(UTC).isoformat())
    )
    yield header
    for t_index, table in enumerate(_ordered_tables()):
        if t_index:
            yield ","
        yield json.dumps(table.name) + ":["
        result = await session.stream(select(table))
        first = True
        async for row in result:
            if not first:
                yield ","
            first = False
            mapping = row._mapping
            record = {col: _jsonable(mapping[col]) for col in mapping.keys()}
            yield json.dumps(record)
        yield "]"
    yield "}}"


@router.get("/export", operation_id="export_all")
async def export_all(
    _: Identity = Depends(require_owner),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    """Download the entire dataset as one JSON document (owner only).

    Every table in the `wild_life` schema, every row, in dependency order. The
    response is a single object keyed by table name; each value is that table's
    rows. Reload is a matter of walking the tables in order and inserting.
    """
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return StreamingResponse(
        _stream_export(session),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="wild-life-export-{stamp}.json"'
        },
    )
