"""Tests for the generic mail service (pure — FakeTransport, no network)."""

import asyncio

from tests._fake_mail import FakeTransport
from wild_life.mail import service
from wild_life.mail.transport import BridgeTransport


def test_build_message_sets_ics_part() -> None:
    msg = service.build_message(
        to="a@x.com",
        subject="Invitation: Sync",
        text_body="hi",
        attachments=[
            (b"BEGIN:VCALENDAR", "text", "calendar", {"method": "REQUEST"}, "i.ics")
        ],
    )
    assert msg["To"] == "a@x.com"
    assert msg["Subject"] == "Invitation: Sync"
    cal = [p for p in msg.walk() if p.get_content_type() == "text/calendar"]
    assert len(cal) == 1
    assert cal[0].get_param("method") == "REQUEST"


def test_send_email_uses_transport() -> None:
    fake = FakeTransport()
    asyncio.run(
        service.send_email(
            fake,
            to="a@x.com",
            subject="s",
            text_body="b",
            attachments=[(b"X", "text", "calendar", {"method": "REQUEST"}, "i.ics")],
        )
    )
    assert len(fake.sent) == 1
    assert fake.sent[0]["To"] == "a@x.com"
    assert fake.sent_methods() == ["REQUEST"]


def test_send_email_multiple_recipients() -> None:
    fake = FakeTransport()
    asyncio.run(
        service.send_email(fake, to=["a@x.com", "b@y.com"], subject="s", text_body="b")
    )
    assert fake.sent[0]["To"] == "a@x.com, b@y.com"


class _FakeIMAP:
    """Just enough imaplib surface to drive BridgeTransport.fetch offline."""

    def __init__(self, uids: list[int], uidvalidity: int = 4242) -> None:
        self._uids = uids
        self._uidvalidity = uidvalidity
        self.commands: list[tuple] = []
        self.readonly: bool | None = None

    def select(self, mailbox: str, readonly: bool = False):
        self.readonly = readonly
        return "OK", [str(len(self._uids)).encode()]

    def response(self, name: str):
        return name, [str(self._uidvalidity).encode()]

    def uid(self, command: str, *args):
        self.commands.append((command, *args))
        if command == "SEARCH":
            if args[0] == "ALL":
                hits = self._uids
            else:
                low = int(args[1].split(":")[0])
                # RFC 3501: `n:*` always matches the highest UID, even below n.
                hits = [u for u in self._uids if u >= low] or self._uids[-1:]
            return "OK", [b" ".join(str(u).encode() for u in hits)]
        if command == "FETCH":
            raw = b"From: a@x.com\r\nSubject: m%s\r\n\r\nbody" % args[0].encode()
            return "OK", [(b"1 (BODY[] {10}", raw), b")"]
        raise AssertionError(command)

    def logout(self) -> None:
        return None


def _bridge() -> BridgeTransport:
    return BridgeTransport(
        smtp_host="h",
        smtp_port=1,
        imap_host="h",
        imap_port=2,
        username="u",
        password="p",
    )


def _with(monkeypatch, imap: _FakeIMAP) -> BridgeTransport:
    bridge = _bridge()
    monkeypatch.setattr(bridge, "_imap", lambda: imap)
    return bridge


def test_fetch_never_marks_mail_seen(monkeypatch) -> None:
    """A bare RFC822 fetch sets \\Seen as a side effect, which silently marked
    211 real messages read. The command must stay a PEEK, and the mailbox must be
    opened read-only so no path here can write a flag at all."""
    imap = _FakeIMAP([7])
    window = _with(monkeypatch, imap).fetch("INBOX")

    assert imap.readonly is True
    fetches = [c for c in imap.commands if c[0] == "FETCH"]
    assert fetches == [("FETCH", "7", "(BODY.PEEK[])")]
    assert not any("RFC822" in str(c) for c in imap.commands)
    assert [m.uid for m in window.messages] == [7]


def test_fetch_without_cursor_reads_everything(monkeypatch) -> None:
    imap = _FakeIMAP([1, 2, 3])
    window = _with(monkeypatch, imap).fetch("INBOX")

    assert window.resynced is True
    assert window.uidvalidity == 4242
    assert [m.uid for m in window.messages] == [1, 2, 3]
    assert ("SEARCH", "ALL") in imap.commands


def test_fetch_with_cursor_reads_only_above_it(monkeypatch) -> None:
    imap = _FakeIMAP([1, 2, 3])
    window = _with(monkeypatch, imap).fetch(
        "INBOX", since_uid=2, expect_uidvalidity=4242
    )

    assert window.resynced is False
    assert [m.uid for m in window.messages] == [3]
    assert ("SEARCH", "UID", "3:*") in imap.commands


def test_fetch_drops_the_star_range_straggler(monkeypatch) -> None:
    """`n:*` matches the highest UID even when it is below n, so an empty window
    comes back holding the newest message. Unfiltered, the cursor never advances
    and that message is re-ingested on every pass, forever."""
    imap = _FakeIMAP([1, 2, 3])
    window = _with(monkeypatch, imap).fetch(
        "INBOX", since_uid=3, expect_uidvalidity=4242
    )

    assert window.messages == []
    assert window.resynced is False


def test_fetch_resyncs_when_uidvalidity_moved(monkeypatch) -> None:
    """Bridge reassigns UIDVALIDITY when it rebuilds its cache; a last_uid
    compared across that boundary names a position that no longer exists."""
    imap = _FakeIMAP([1, 2, 3], uidvalidity=9999)
    window = _with(monkeypatch, imap).fetch(
        "INBOX", since_uid=2, expect_uidvalidity=4242
    )

    assert window.resynced is True
    assert window.uidvalidity == 9999
    assert [m.uid for m in window.messages] == [1, 2, 3]


def test_transport_cannot_write_to_the_mailbox() -> None:
    """The inbox is Proton's, not ours. Two designs put our bookkeeping in it —
    \\Seen and the WLCalIngested keyword — and both leaked into real mail."""
    assert not hasattr(BridgeTransport, "mark_handled")
    assert not hasattr(BridgeTransport, "store")


class _Conn:
    """Records which constructor opened it and whether STARTTLS was issued."""

    opened: list[tuple[str, "_Conn"]] = []

    def __init__(self, kind: str) -> None:
        self.kind = kind
        self.starttls_called = False
        _Conn.opened.append((kind, self))

    def starttls(self) -> None:
        self.starttls_called = True

    def login(self, *_: object) -> None:
        return None

    def send_message(self, *_: object) -> None:
        return None

    def quit(self) -> None:
        return None


def _patch_connections(monkeypatch) -> None:
    _Conn.opened = []
    import imaplib
    import smtplib

    monkeypatch.setattr(smtplib, "SMTP", lambda *a, **k: _Conn("SMTP"))
    monkeypatch.setattr(smtplib, "SMTP_SSL", lambda *a, **k: _Conn("SMTP_SSL"))
    monkeypatch.setattr(imaplib, "IMAP4", lambda *a, **k: _Conn("IMAP4"))
    monkeypatch.setattr(imaplib, "IMAP4_SSL", lambda *a, **k: _Conn("IMAP4_SSL"))


def _transport(implicit_tls: bool) -> BridgeTransport:
    return BridgeTransport(
        smtp_host="h",
        smtp_port=1,
        imap_host="h",
        imap_port=2,
        username="u",
        password="p",
        implicit_tls=implicit_tls,
    )


def test_default_uses_starttls(monkeypatch) -> None:
    """Proton Bridge speaks plaintext-then-STARTTLS; that stays the default."""
    _patch_connections(monkeypatch)
    t = _transport(implicit_tls=False)
    t.send(service.build_message(to="a@x.com", subject="s", text_body="b"))
    t._imap()
    assert [(k, c.starttls_called) for k, c in _Conn.opened] == [
        ("SMTP", True),
        ("IMAP4", True),
    ]


def test_implicit_tls_skips_starttls(monkeypatch) -> None:
    """Stalwart only offers implicit TLS (465/993); STARTTLS there would fail."""
    _patch_connections(monkeypatch)
    t = _transport(implicit_tls=True)
    t.send(service.build_message(to="a@x.com", subject="s", text_body="b"))
    t._imap()
    assert [(k, c.starttls_called) for k, c in _Conn.opened] == [
        ("SMTP_SSL", False),
        ("IMAP4_SSL", False),
    ]
