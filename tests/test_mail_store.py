# tests/test_mail_store.py
from datetime import datetime

from lowass_sync.mail.model import MailMessage, MailRow
from lowass_sync.mail.store import Store, fts_query, iter_rows


def message(subject="Project kickoff", body="Please find the agenda.", row_id="row-1", minute=16):
    return MailMessage(subject, "Novak Jan", "Svoboda Petr", datetime(2026, 12, 9, 15, minute), body, row_id=row_id)


def test_add_message_is_idempotent():
    store = Store(":memory:")
    assert store.add_message(message()) is True
    assert store.add_message(message()) is False
    assert store.counts() == {"rows": 0, "messages": 1}
    assert len(store.search("agenda")) == 1  # not indexed twice


def test_add_row_is_idempotent_and_iter_rows_counts_new():
    store = Store(":memory:")
    rows = [MailRow("a", "text a"), MailRow("b", "text b", unread=True), MailRow("a", "text a")]
    assert iter_rows(store, rows) == 2
    assert iter_rows(store, rows) == 0
    assert store.counts()["rows"] == 2


def test_known_row_ids_joins_rows_and_messages():
    store = Store(":memory:")
    store.add_row(MailRow("listed", "x"))
    store.add_message(message(row_id="read"))
    store.add_message(message(subject="No row id", row_id=""))
    assert store.known_row_ids() == {"listed", "read"}


def test_repeated_row_refreshes_the_unread_flag():
    store = Store(":memory:")
    store.add_row(MailRow("r1", "x", unread=False))
    store.add_row(MailRow("r1", "x", unread=True))
    assert store.counts()["rows"] == 1
    assert store.db.execute("SELECT unread FROM rows WHERE row_id = 'r1'").fetchone()[0] == 1


def test_read_row_ids_only_rows_with_a_body():
    store = Store(":memory:")
    store.add_row(MailRow("listed", "x"))
    store.add_message(message(row_id="read"))
    assert store.read_row_ids() == {"read"}


def test_search_hit_and_miss():
    store = Store(":memory:")
    store.add_message(message())
    hits = store.search("agenda")
    assert len(hits) == 1
    assert hits[0]["subject"] == "Project kickoff"
    assert hits[0]["sender"] == "Novak Jan"
    assert hits[0]["received"] == "2026-12-09T15:16:00"
    assert "[agenda]" in hits[0]["snippet"]
    assert store.search("nonexistent") == []
    assert store.search("   ") == []


def test_search_ignores_diacritics_both_ways():
    store = Store(":memory:")
    store.add_message(message(subject="Schůzka týmu", body="Sejdeme se v pátek."))
    assert len(store.search("schuzka")) == 1
    assert len(store.search("PÁTEK")) == 1
    assert len(store.search("Novák")) == 1  # sender is Novak, query has the accent


def test_search_query_with_fts_syntax_is_quoted():
    store = Store(":memory:")
    store.add_message(message(body='He said "go" - and left (quickly) AND NOT stayed'))
    assert len(store.search('"go" - (quickly)')) == 1
    assert store.search('NEAR( "') == []
    assert fts_query('a "b"') == '"a" """b"""'


def test_search_limit():
    store = Store(":memory:")
    for minute in range(5):
        store.add_message(message(minute=minute))
    assert len(store.search("agenda", limit=3)) == 3


def test_file_store_creates_parent_and_persists(tmp_path):
    path = tmp_path / "nested" / "dir" / "mail.db"
    store = Store(path)
    store.add_message(message())
    store.add_row(MailRow("r", "t"))
    store.close()
    again = Store(path)
    assert again.counts() == {"rows": 1, "messages": 1}
    assert again.add_message(message()) is False
    assert len(again.search("kickoff")) == 1
    again.close()
