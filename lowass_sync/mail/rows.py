# lowass_sync/mail/rows.py
"""Parses the name of one message-list row of the new Outlook (pure, no Windows imports). STUB: filled in by the pure worker."""
from __future__ import annotations

from lowass_sync.mail.model import MailRow


def parse_row(row_id: str, name: str) -> MailRow:
    """name looks like: 'Sbaleno [Obsahuje přílohy] [Externí odesílatel] [Zodpovězeno] <senders> <subject> <time> <preview>'."""
    raise NotImplementedError
