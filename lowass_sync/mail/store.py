# lowass_sync/mail/store.py
"""SQLite + FTS5 archive of read messages. STUB: filled in by the pure worker."""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from lowass_sync.mail.model import MailMessage, MailRow


class Store:
    def __init__(self, path: str | Path) -> None:
        raise NotImplementedError

    def known_row_ids(self) -> set[str]:
        """Row GUIDs already stored (to skip re-reading)."""
        raise NotImplementedError

    def add_row(self, row: MailRow) -> None:
        """Remember a list row without body (phase 1). Idempotent by row_id."""
        raise NotImplementedError

    def add_message(self, msg: MailMessage) -> bool:
        """Store a full message, keyed by model.uid(msg). True when it was new, False when already stored."""
        raise NotImplementedError

    def search(self, query: str, limit: int = 10) -> list[dict]:
        """FTS5 search over subject, sender, body and row text; dicts with uid, subject, sender, received, snippet."""
        raise NotImplementedError

    def counts(self) -> dict[str, int]:
        """{'rows': n, 'messages': n}"""
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError


def iter_rows(store: Store, rows: Iterable[MailRow]) -> int:
    """Adds all rows, returns how many were new."""
    raise NotImplementedError
