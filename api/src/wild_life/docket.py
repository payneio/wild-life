"""Talking to docket.

Docket holds what is owed *between parties*; wild-life holds the intention and
your own record of what you did. `api/docs/domain.md` -> *Core and external*
places this exactly where the iCalendar record sits relative to a moment: the
moment is yours and survives docket's deletion, the entry is the state a second
party can also read.

**Every failure here is soft, and that is not laziness.** The rule is that core
may not depend on external. A moment is authored; losing it because another
service was restarting would be losing your record of something you did. So the
moment is written first and unconditionally, this is attempted after, and a
failure is reported rather than raised — silence about a failure is the thing
S44 exists to prevent, so it is returned to the caller instead of swallowed.
"""

import logging
import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

import httpx

from wild_life.config import settings

log = logging.getLogger(__name__)


#: Wild-life's half of the reference vocabulary. Docket never resolves these.
def task_ref(task_id: uuid.UUID) -> str:
    return f"wild-life:task:{task_id}"


def person_ref(person_id: uuid.UUID) -> str:
    return f"wild-life:person:{person_id}"


def enabled() -> bool:
    return bool(settings.docket_url and settings.docket_token)


class DocketError(Exception):
    """Docket said no, or said nothing. Never raised into a write path."""


#: Which run the calls being made belong to, as a W3C ``traceparent``. Docket
#: keeps the trace id on every move, and shows moves that share one as a single
#: run -- so "found the open entry, then moved it" reads as one act of yours.
_RUN: ContextVar[str | None] = ContextVar("docket_run", default=None)


def _new_traceparent() -> str:
    return f"00-{secrets.token_hex(16)}-{secrets.token_hex(8)}-01"


@contextmanager
def one_run() -> Iterator[None]:
    """Make every docket call inside this block one run. Nested blocks join the
    outer one rather than starting their own."""
    token = _RUN.set(_new_traceparent()) if _RUN.get() is None else None
    try:
        yield
    finally:
        if token is not None:
            _RUN.reset(token)


async def _call(method: str, path: str, **kw: Any) -> Any:
    # Only to docket: this is the one client that carries trace context. A
    # header on every outbound request (the geocoder, say) would hand a third
    # party an id for what you were doing.
    headers = {
        "Authorization": f"Bearer {settings.docket_token}",
        "traceparent": _RUN.get() or _new_traceparent(),
    }
    async with httpx.AsyncClient(base_url=settings.docket_url, timeout=5.0) as c:
        r = await c.request(method, path, headers=headers, **kw)
        if r.status_code >= 400:
            raise DocketError(f"{r.status_code} {r.text[:200]}")
        return r.json()


async def open_entry_for(task_id: uuid.UUID) -> dict | None:
    """The live conversation about this task that you asked for, if there is one.

    A task can have several: a delegate who hands part of it on opens a second
    entry with the same subject (S48), and docket lists the latest-moved first.
    Taking that one showed — and moved — a conversation between two other
    parties as if it were yours (2026-08-22). Yours is the one you requested.
    """
    rows = await _call("GET", "/entries", params={"subject": task_ref(task_id)})
    me = owner_party()
    if not me:
        return rows[0] if rows else None
    return next((r for r in rows if r.get("requester") == me), None)


async def entry_for(task_id: uuid.UUID) -> dict | None:
    """Read-only, for display. Returns None when docket is off or unreachable —
    the caller must render that as *unknown*, never as *unassigned*."""
    if not enabled():
        return None
    try:
        return await open_entry_for(task_id)
    except (DocketError, httpx.HTTPError) as exc:
        log.warning("docket unreachable reading task %s: %s", task_id, exc)
        return None


async def offer(
    task_id: uuid.UUID,
    *,
    delegate: str,
    label: str | None,
    terms: str | None,
    note: str | None,
) -> dict:
    return await _call(
        "POST",
        "/entries",
        json={
            "subject": task_ref(task_id),
            "subject_label": label,
            "delegate": delegate,
            "terms": terms,
            "note": note,
        },
    )


#: Moves only the delegate may make. Wild-life always calls as *you*, so when you
#: press "Declined" you are writing down what they did — docket keeps whose move
#: it was separate from who typed it, and marks the difference unattested.
DELEGATE_MOVES = frozenset({"counter", "accept", "decline", "deliver", "redirect"})


async def move(
    entry_id: str,
    verb: str,
    *,
    note: str | None = None,
    to: str | None = None,
    on_behalf_of: str | None = None,
) -> dict:
    body: dict[str, Any] = {"move": verb, "note": note}
    if to:
        body["to"] = to
    if on_behalf_of:
        body["on_behalf_of"] = on_behalf_of
    return await _call("POST", f"/entries/{entry_id}/moves", json=body)


async def record(
    task_id: uuid.UUID,
    verb: str,
    *,
    person_id: uuid.UUID | None,
    label: str | None,
    terms: str | None,
    note: str | None,
) -> tuple[dict | None, str | None]:
    """Mirror one move into docket. Returns ``(entry, error)`` — never raises.

    An ``offer`` opens the conversation; everything else advances the open one.
    If there is no open entry to advance, that is reported rather than invented:
    a move about a conversation nobody is having is a defect worth seeing.
    """
    if not enabled():
        return None, None
    with one_run():
        return await _record(
            task_id, verb, person_id=person_id, label=label, terms=terms, note=note
        )


async def _record(
    task_id: uuid.UUID,
    verb: str,
    *,
    person_id: uuid.UUID | None,
    label: str | None,
    terms: str | None,
    note: str | None,
) -> tuple[dict | None, str | None]:
    try:
        if verb == "offer":
            if person_id is None:
                return None, "offer needs someone to offer it to"
            return await offer(
                task_id,
                delegate=person_ref(person_id),
                label=label,
                terms=terms,
                note=note,
            ), None
        entry = await open_entry_for(task_id)
        if entry is None:
            return None, f"no open entry for this task to {verb}"
        to = person_ref(person_id) if (verb == "redirect" and person_id) else None
        behalf = entry.get("delegate") if verb in DELEGATE_MOVES else None
        return await move(
            entry["id"], verb, note=note, to=to, on_behalf_of=behalf
        ), None
    except (DocketError, httpx.HTTPError) as exc:
        log.warning("docket move %s on task %s failed: %s", verb, task_id, exc)
        return None, str(exc)


def owner_party() -> str:
    """The party the owner acts as in docket."""
    return person_ref(settings.self_person_id) if settings.self_person_id else ""


async def entries_for(party: str, *, as_delegate: bool | None = None) -> list[dict]:
    """Open entries this party is in or answers for. `as_delegate` filters
    direction: True is what you are being asked, False is what you are waiting
    on -- as requester, or as accountable for something asked on your behalf."""
    rows = await _call("GET", "/entries", params={"party": party})
    if as_delegate is None:
        return rows
    if as_delegate:
        return [r for r in rows if r.get("delegate") == party]
    # What you are waiting on includes what cos asked for on your behalf: cos is
    # the requester and you are accountable, which `party` does not match.
    asked = [r for r in rows if r.get("requester") == party]
    seen = {r["id"] for r in asked}
    answered_for = await _call("GET", "/entries", params={"accountable": party})
    return asked + [r for r in answered_for if r["id"] not in seen]
