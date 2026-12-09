# tests/test_mail_search.py
import json
from datetime import datetime

from lowass_sync.mail.mail_search import main
from lowass_sync.mail.model import MailMessage
from lowass_sync.mail.store import Store


def make_db(tmp_path):
    path = tmp_path / "mail.db"
    store = Store(path)
    store.add_message(MailMessage("Schůzka týmu", "Novak Jan", "Svoboda Petr", datetime(2026, 12, 9, 15, 16), "Sejdeme se v pátek."))
    store.close()
    return str(path)


def test_text_output(tmp_path, capsys):
    assert main(["--db", make_db(tmp_path), "patek"]) == 0
    out = capsys.readouterr().out
    assert "2026-12-09T15:16:00" in out
    assert "Novak Jan" in out
    assert "Schůzka týmu" in out
    assert "[pátek]" in out  # snippet marks the body hit


def test_json_output(tmp_path, capsys):
    assert main(["--db", make_db(tmp_path), "pátek", "--json", "--limit", "5"]) == 0
    hits = json.loads(capsys.readouterr().out)
    assert [h["subject"] for h in hits] == ["Schůzka týmu"]
    assert set(hits[0]) == {"uid", "subject", "sender", "received", "snippet"}


def test_miss_returns_one_and_prints_nothing(tmp_path, capsys):
    assert main(["--db", make_db(tmp_path), "nonexistent"]) == 1
    assert capsys.readouterr().out == ""
