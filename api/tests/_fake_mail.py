"""A fake MailTransport for tests — captures sends, replays canned inbound mail.

Implements the `MailTransport` protocol so it drops into
``app.dependency_overrides[get_transport]`` with no real Bridge.
"""

from __future__ import annotations

from email import message_from_bytes
from email.message import EmailMessage, Message

from wild_life.mail.ics import build_reply, build_request
from wild_life.mail.transport import FetchedMessage, MailboxWindow


def make_ics_email(from_addr: str, ics_bytes: bytes, method: str) -> Message:
    """Build a raw email carrying an .ics part (an inbound invite/reply)."""
    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = "paul@payne.io"
    msg["Subject"] = "calendar"
    msg.set_content("see attachment")
    msg.add_attachment(
        ics_bytes,
        maintype="text",
        subtype="calendar",
        params={"method": method, "charset": "UTF-8"},
        filename="invite.ics",
    )
    return message_from_bytes(msg.as_bytes())


class FakeTransport:
    """Records outbound messages; serves inbound ones from a fake mailbox.

    The inbound half models a real mailbox rather than a queue: messages keep
    ascending UIDs and are *never* consumed by being read. What stops the tick
    re-ingesting them is the stored cursor — which is the thing worth testing,
    and which a self-draining queue would hide.
    """

    def __init__(self, inbound: list[Message] | None = None) -> None:
        self.sent: list[EmailMessage] = []
        self.uidvalidity = 1
        self._mailbox: list[FetchedMessage] = []
        self.fetches: list[int | None] = []  # since_uid per call, for assertions
        for msg in inbound or []:
            self.deliver(msg)

    def deliver(self, msg: Message) -> int:
        """Put one message in the mailbox, as the server would. Returns its UID."""
        uid = (self._mailbox[-1].uid if self._mailbox else 0) + 1
        self._mailbox.append(FetchedMessage(uid=uid, message=msg))
        return uid

    def rebuild_uid_space(self) -> None:
        """What Proton Bridge does when it rebuilds its cache: same messages,
        new UIDVALIDITY, so every stored UID stops meaning anything."""
        self.uidvalidity += 1

    def send(self, msg: EmailMessage) -> None:
        self.sent.append(msg)

    def fetch(
        self,
        mailbox: str,
        *,
        since_uid: int | None = None,
        expect_uidvalidity: int | None = None,
    ) -> MailboxWindow:
        self.fetches.append(since_uid)
        resynced = since_uid is None or expect_uidvalidity != self.uidvalidity
        messages = [
            m
            for m in self._mailbox
            if resynced or since_uid is None or m.uid > since_uid
        ]
        return MailboxWindow(
            uidvalidity=self.uidvalidity, messages=messages, resynced=resynced
        )

    # --- introspection helpers for tests ---
    def sent_methods(self) -> list[str]:
        return [self._method(m) for m in self.sent]

    def sent_to_with_method(self, method: str) -> list[str]:
        out: list[str] = []
        for m in self.sent:
            if self._method(m) == method:
                out.append(str(m["To"]))
        return out

    @staticmethod
    def _method(msg: EmailMessage) -> str:
        for part in msg.walk():
            if part.get_content_type() == "text/calendar":
                return str(part.get_param("method") or "").upper()
        return ""


__all__ = ["FakeTransport", "make_ics_email", "build_request", "build_reply"]
