# lowass_sync/mail/model.py
"""Shared by the Outlook mail reader (Windows) and the store (pure): one list row and one full message."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class MailRow:
    """One row of the message list. The UI name has no delimiter between sender and subject, so they stay in `text`."""
    row_id: str  # automation id (GUID); NOT proven stable across Outlook restarts
    text: str  # row name without the leading state words, i.e. "senders subject <time> preview"
    when: str = ""  # the time/date token as shown ("15:37", "09.12.2026"); "" when not found
    unread: bool = False
    attachments: bool = False
    external: bool = False
    answered: bool = False


@dataclass(frozen=True)
class MailMessage:
    """A message read from the reading pane (structured headers + body text)."""
    subject: str
    sender: str
    to: str
    received: datetime | None  # naive local time as shown by Outlook
    body: str
    folder: str = "inbox"
    attachments: bool = False
    external: bool = False
    row_id: str = ""


def uid(msg: MailMessage) -> str:
    """Content key that survives a changed row GUID: sender, subject and the minute of reception."""
    stamp = msg.received.strftime("%Y%m%d%H%M") if msg.received else ""
    raw = "\x1f".join((msg.sender.strip().lower(), " ".join(msg.subject.split()).lower(), stamp))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
