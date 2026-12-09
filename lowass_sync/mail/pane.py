# lowass_sync/mail/pane.py
"""Parses the reading pane of the new Outlook from UIA nodes (pure, no Windows imports).

Depth-first order of the pane: Text subject, Text 'Externí' badge (optional), Text 'Od: <sender>' (a Button child with the
same name is ignored), Text 'Komu: <recipients>', Text '<weekday> dd.mm.yyyy HH:MM', warning banners, then the Document
'Text zprávy' / 'Message body' whose descendant Text nodes are the body.
"""
from __future__ import annotations

import re
from datetime import datetime

from lowass_sync.calendar.outlook_name import fold
from lowass_sync.mail.model import MailMessage
from lowass_sync.uia.tree import Node

PANE_NAMES = ("podokno pro cteni", "reading pane")
BODY_NAMES = ("text zpravy", "message body")
EXTERNAL_BADGES = ("externi", "external")
FROM_PREFIXES = ("od:", "from:")
TO_PREFIXES = ("komu:", "to:")
LINE_BREAK_PX = 12  # a body Text whose top differs by more than this from the previous one starts a new line
RECEIVED = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4}) (\d{1,2}):(\d{2})")


def parse_received(text: str) -> datetime | None:
    """'St 09.12.2026 15:16' -> naive datetime; None when the text has no valid date and time."""
    found = RECEIVED.search(text)
    if not found:
        return None
    day, month, year, hour, minute = (int(g) for g in found.groups())
    try:
        return datetime(year, month, day, hour, minute)
    except ValueError:
        return None


def _after_prefix(name: str, prefixes: tuple[str, ...]) -> str | None:
    text = " ".join(name.split())
    for prefix in prefixes:
        if fold(text).startswith(prefix):
            return text[len(prefix):].strip()
    return None


def header_texts(nodes: list[Node], document_index: int) -> list[str]:
    """Non-empty Text names between the reading pane group and the body document, in order (Buttons are skipped)."""
    first = next(
        (i for i in range(document_index - 1, -1, -1) if nodes[i].control_type == "Group" and fold(nodes[i].name.strip()) in PANE_NAMES),
        -1,
    )
    names = (" ".join(n.name.split()) for n in nodes[first + 1:document_index] if n.control_type == "Text")
    return [name for name in names if name]


def body_text(texts: list[Node]) -> str:
    """Joins Text names with a space; a vertical jump between two consecutive nodes starts a new line."""
    out = ""
    previous: Node | None = None
    previous_name = ""
    for node in texts:
        name = " ".join(node.name.split())
        if not name or name == previous_name:
            continue
        if previous is not None:
            out += "\n" if abs(node.rect[1] - previous.rect[1]) > LINE_BREAK_PX else " "
        out += name
        previous, previous_name = node, name
    return out


def parse_pane(nodes: list[Node], row_id: str = "") -> MailMessage | None:
    """nodes = depth-first walk of the Outlook window (see uia.tree.collect). None when no message is open in the pane."""
    start = next(
        (i for i, n in enumerate(nodes) if n.control_type == "Document" and fold(n.name.strip()) in BODY_NAMES), None
    )
    if start is None:
        return None
    document = nodes[start]
    body_nodes = []
    for node in nodes[start + 1:]:
        if node.depth <= document.depth:
            break
        if node.control_type == "Text":
            body_nodes.append(node)

    headers = header_texts(nodes, start)
    subject = headers[0] if headers else ""
    sender = to = ""
    received: datetime | None = None
    external = False
    for name in headers[1:]:
        if fold(name) in EXTERNAL_BADGES:
            external = True
        elif (value := _after_prefix(name, FROM_PREFIXES)) is not None:
            sender = sender or value
        elif (value := _after_prefix(name, TO_PREFIXES)) is not None:
            to = to or value
        elif received is None:
            received = parse_received(name)
    return MailMessage(
        subject=subject,
        sender=sender,
        to=to,
        received=received,
        body=body_text(body_nodes),
        external=external,
        row_id=row_id,
    )
