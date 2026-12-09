# lowass_sync/mail/store.py
"""SQLite + FTS5 archive of read messages (stdlib only). The FTS table is kept in step with `messages` by inserting into
both inside one transaction; its rowid equals the rowid of the message."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from lowass_sync.mail.model import MailMessage, MailRow, uid

SCHEMA = """
CREATE TABLE IF NOT EXISTS rows (
    row_id TEXT PRIMARY KEY, text TEXT NOT NULL, when_ TEXT NOT NULL, unread INTEGER NOT NULL,
    attachments INTEGER NOT NULL, external INTEGER NOT NULL, answered INTEGER NOT NULL, seen_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
    uid TEXT PRIMARY KEY, row_id TEXT NOT NULL, subject TEXT NOT NULL, sender TEXT NOT NULL, to_ TEXT NOT NULL,
    received TEXT NOT NULL, folder TEXT NOT NULL, body TEXT NOT NULL, attachments INTEGER NOT NULL,
    external INTEGER NOT NULL, stored_at TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    subject, sender, body, tokenize = 'unicode61 remove_diacritics 2');
"""
def fts_query(text: str) -> str:
    """Every whitespace-separated token as a quoted FTS5 string (implicit AND); '' when there is no token."""
    return " ".join('"' + token.replace('"', '""') + '"' for token in text.split())


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | Path) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        with self.db:
            self.db.executescript(SCHEMA)

    def known_row_ids(self) -> set[str]:
        """Row GUIDs already stored (to skip re-reading): list rows and the rows of stored messages."""
        found = self.db.execute("SELECT row_id FROM rows UNION SELECT row_id FROM messages WHERE row_id != ''")
        return {r[0] for r in found}

    def read_row_ids(self) -> set[str]:
        """Row GUIDs whose message body is already stored (phase 2 skips these)."""
        return {r[0] for r in self.db.execute("SELECT row_id FROM messages WHERE row_id != ''")}

    def add_row(self, row: MailRow) -> None:
        """Remember a list row without body (phase 1). One row per row_id; a repeat refreshes its state flags."""
        with self.db:
            self.db.execute(
                # state flags change over time (unread -> read), so a repeated row refreshes them; seen_at keeps the first sight
                "INSERT INTO rows VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(row_id) DO UPDATE SET "
                "text = excluded.text, when_ = excluded.when_, unread = excluded.unread, attachments = excluded.attachments, "
                "external = excluded.external, answered = excluded.answered",
                (row.row_id, row.text, row.when, row.unread, row.attachments, row.external, row.answered, _now()),
            )

    def add_message(self, msg: MailMessage) -> bool:
        """Store a full message, keyed by model.uid(msg). True when it was new, False when already stored."""
        key = uid(msg)
        with self.db:
            cursor = self.db.execute(
                "INSERT OR IGNORE INTO messages VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (key, msg.row_id, msg.subject, msg.sender, msg.to, msg.received.isoformat() if msg.received else "",
                 msg.folder, msg.body, msg.attachments, msg.external, _now()),
            )
            if cursor.rowcount == 0:
                return False
            self.db.execute(
                "INSERT INTO messages_fts (rowid, subject, sender, body) VALUES (?, ?, ?, ?)",
                (cursor.lastrowid, msg.subject, msg.sender, msg.body),
            )
        return True

    def search(self, query: str, limit: int = 10) -> list[dict]:
        """FTS5 search over subject, sender and body; dicts with uid, subject, sender, received, snippet."""
        match = fts_query(query)
        if not match:
            return []
        found = self.db.execute(
            # snippet column 2 = body of messages_fts; only the two ? values come from the caller
            "SELECT m.uid, m.subject, m.sender, m.received, snippet(messages_fts, 2, '[', ']', '...', 12) AS snippet "
            "FROM messages_fts JOIN messages m ON m.rowid = messages_fts.rowid "
            "WHERE messages_fts MATCH ? ORDER BY rank LIMIT ?",
            (match, limit),
        )
        return [dict(r) for r in found]

    def counts(self) -> dict[str, int]:
        """{'rows': n, 'messages': n}"""
        rows = self.db.execute("SELECT COUNT(*) FROM rows").fetchone()[0]
        messages = self.db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        return {"rows": rows, "messages": messages}

    def close(self) -> None:
        self.db.close()


def iter_rows(store: Store, rows: Iterable[MailRow]) -> int:
    """Adds all rows, returns how many were new."""
    added = 0
    for row in rows:
        before = store.counts()["rows"]
        store.add_row(row)
        added += store.counts()["rows"] - before
    return added
