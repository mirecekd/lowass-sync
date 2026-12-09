# lowass_sync/mail/pane.py
"""Parses the reading pane of the new Outlook from UIA nodes (pure). STUB: filled in by the pure worker."""
from __future__ import annotations

from lowass_sync.mail.model import MailMessage
from lowass_sync.uia.tree import Node


def parse_pane(nodes: list[Node], row_id: str = "") -> MailMessage | None:
    """nodes = depth-first walk of the Outlook window (see uia.tree.collect). None when no message is open in the pane."""
    raise NotImplementedError
