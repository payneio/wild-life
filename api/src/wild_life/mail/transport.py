"""Mail transport — the blocking SMTP/IMAP boundary against the mail server.

`MailTransport` is a narrow `Protocol` so the service layer (and tests) can swap
in a fake. `BridgeTransport` is the real thing: stdlib ``smtplib``/``imaplib``.
It was written against the local Proton Bridge (STARTTLS SMTP :1025 / IMAP
:1143), still the default; ``implicit_tls=True`` speaks TLS from the first byte
instead, for servers like Stalwart (SMTP :465 / IMAP :993). Every method here is
**synchronous and blocking** — callers wrap them in ``asyncio.to_thread`` (see
``service.py``). Lifted from the calendar-mail sidecar's proven send/fetch paths.

**This module never writes to the mailbox.** The inbox belongs to Proton, not to
us; how far we have read is our fact and is kept on our side of the boundary (see
`models.ops.MailboxCursor`). Two earlier designs put it in the mailbox instead and
both leaked: a bare ``RFC822`` fetch sets ``\\Seen`` as a side effect and marked
211 real messages read, and the ``WLCalIngested`` keyword wrote a flag into every
message we ingested. `SELECT` is therefore read-only and the fetch is a `PEEK`.
"""

from __future__ import annotations

import email
import imaplib
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage, Message
from typing import Protocol


@dataclass
class FetchedMessage:
    """One fetched message: its server-side UID plus the parsed email."""

    uid: int
    message: Message


@dataclass
class MailboxWindow:
    """What one fetch saw, and the UID space it is relative to.

    ``uidvalidity`` qualifies every UID in ``messages``: it is the server's
    promise that the numbering has not been rebuilt underneath us, and a cursor
    stored without it is a number that silently means something else after a
    Bridge resync. ``resynced`` is true when the window is the whole mailbox
    because that promise was broken (or because there was no cursor yet).
    """

    uidvalidity: int
    messages: list[FetchedMessage] = field(default_factory=list)
    resynced: bool = False


class MailTransport(Protocol):
    """The minimal SMTP+IMAP surface the calendar-mail tick needs."""

    def send(self, msg: EmailMessage) -> None:
        """Deliver one already-built message over SMTP."""
        ...

    def fetch(
        self,
        mailbox: str,
        *,
        since_uid: int | None = None,
        expect_uidvalidity: int | None = None,
    ) -> MailboxWindow:
        """Return messages in ``mailbox`` with a UID above ``since_uid``.

        ``since_uid=None`` means the whole mailbox — the seeding pass. So does a
        ``expect_uidvalidity`` that no longer matches the server's, since in that
        case ``since_uid`` names a position in a numbering that no longer exists.
        """
        ...


class BridgeTransport:
    """Concrete transport over the local Proton Bridge."""

    def __init__(
        self,
        *,
        smtp_host: str,
        smtp_port: int,
        imap_host: str,
        imap_port: int,
        username: str,
        password: str,
        implicit_tls: bool = False,
    ) -> None:
        self._smtp_host = smtp_host
        self._smtp_port = smtp_port
        self._imap_host = imap_host
        self._imap_port = imap_port
        self._username = username
        self._password = password
        self._implicit_tls = implicit_tls

    def send(self, msg: EmailMessage) -> None:
        if self._implicit_tls:
            smtp = smtplib.SMTP_SSL(self._smtp_host, self._smtp_port)
        else:
            smtp = smtplib.SMTP(self._smtp_host, self._smtp_port)
            smtp.starttls()
        try:
            smtp.login(self._username, self._password)
            smtp.send_message(msg)
        finally:
            smtp.quit()

    def _imap(self) -> imaplib.IMAP4:
        if self._implicit_tls:
            imap: imaplib.IMAP4 = imaplib.IMAP4_SSL(self._imap_host, self._imap_port)
        else:
            imap = imaplib.IMAP4(self._imap_host, self._imap_port)
            imap.starttls()
        imap.login(self._username, self._password)
        return imap

    def fetch(
        self,
        mailbox: str,
        *,
        since_uid: int | None = None,
        expect_uidvalidity: int | None = None,
    ) -> MailboxWindow:
        imap = self._imap()
        try:
            # readonly: EXAMINE rather than SELECT, so no code path below can
            # write a flag even by accident. It reports UIDVALIDITY the same way.
            imap.select(mailbox, readonly=True)
            uidvalidity = self._uidvalidity(imap, mailbox)

            resynced = since_uid is None or expect_uidvalidity != uidvalidity
            uids = self._search(imap, None if resynced else since_uid)

            messages = [
                fetched
                for uid in uids
                if (fetched := self._fetch_one(imap, uid)) is not None
            ]
            return MailboxWindow(
                uidvalidity=uidvalidity, messages=messages, resynced=resynced
            )
        finally:
            try:
                imap.logout()
            except imaplib.IMAP4.error:
                pass

    @staticmethod
    def _uidvalidity(imap: imaplib.IMAP4, mailbox: str) -> int:
        """The selected mailbox's UIDVALIDITY, from SELECT's untagged response."""
        typ, data = imap.response("UIDVALIDITY")
        if typ == "UIDVALIDITY" and data and data[0]:
            return int(data[0])
        # Some servers only volunteer it on STATUS. Failing to read it at all
        # would silently pin us to a stale cursor, so fall back rather than guess.
        typ, data = imap.status(mailbox, "(UIDVALIDITY)")
        if typ == "OK" and data and data[0]:
            raw = data[0].decode() if isinstance(data[0], bytes) else str(data[0])
            digits = raw.partition("UIDVALIDITY")[2].strip(" ()\t")
            return int(digits.split()[0])
        raise imaplib.IMAP4.error(f"no UIDVALIDITY for {mailbox!r}")

    @staticmethod
    def _search(imap: imaplib.IMAP4, since_uid: int | None) -> list[int]:
        if since_uid is None:
            typ, data = imap.uid("SEARCH", "ALL")
        else:
            typ, data = imap.uid("SEARCH", "UID", f"{since_uid + 1}:*")
        if typ != "OK" or not data or not data[0]:
            return []
        uids = sorted(int(raw) for raw in data[0].split())
        # RFC 3501: a range ending in `*` matches the highest UID in the mailbox
        # even when it is below the start, so an empty window comes back holding
        # the newest message. Filtering here is not belt-and-braces; without it
        # the cursor never advances and the last message is re-ingested forever.
        return [uid for uid in uids if since_uid is None or uid > since_uid]

    @staticmethod
    def _fetch_one(imap: imaplib.IMAP4, uid: int) -> FetchedMessage | None:
        # BODY.PEEK[], never RFC822: a plain RFC822 fetch sets \Seen as a side
        # effect, which is what marked the whole inbox read.
        typ, msg_data = imap.uid("FETCH", str(uid), "(BODY.PEEK[])")
        if typ != "OK" or not msg_data or not msg_data[0]:
            return None
        raw = msg_data[0][1]
        if not isinstance(raw, (bytes, bytearray)):
            return None
        return FetchedMessage(uid=uid, message=email.message_from_bytes(bytes(raw)))
