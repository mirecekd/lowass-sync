# tests/test_mail_sync.py
import argparse

import pytest

from lowass_sync import mail_sync
from lowass_sync.mail.model import MailMessage, MailRow


class Clock:
    now = 0.0

    def sleep(self, seconds):
        self.now += seconds

    def __call__(self):
        return self.now


class FakeStore:
    def __init__(self, known=()):
        self.known, self.rows, self.messages, self.closed = set(known), [], [], False

    def known_row_ids(self):
        return set(self.known)

    def read_row_ids(self):
        return set(self.known)

    def add_row(self, row):
        self.rows.append(row)

    def add_message(self, msg):
        new = msg.subject not in {m.subject for m in self.messages}
        self.messages.append(msg)
        return new

    def close(self):
        self.closed = True


def args_for(tmp_path, **kw):
    base = {"db": str(tmp_path / "mail.db"), "limit": 20, "read_bodies": 0, "dry_run": False}
    return argparse.Namespace(**{**base, **kw})


def msg(subject, body="b"):
    return MailMessage(subject, "alice@example.test", "bob@example.test", None, body)


def rows_of(*ids):
    return [MailRow(i, f"text {i}") for i in ids]


def patch_store(monkeypatch, store):
    monkeypatch.setattr(mail_sync.mail_store, "Store", lambda path: store)
    monkeypatch.setattr(mail_sync.mail_store, "iter_rows", lambda s, rows: sum(r.row_id not in s.known for r in rows) or 0)


def test_help_and_usage(capsys):
    with pytest.raises(SystemExit) as exc:
        mail_sync.parse(["--help"])
    assert exc.value.code == 0
    for bad in ([], ["--db", "x", "--limit", "0"], ["--db", "x", "--read-bodies", "-1"]):
        with pytest.raises(SystemExit) as exc:
            mail_sync.parse(bad)
        assert exc.value.code == 2
    parsed = mail_sync.parse(["--db", "x"])
    assert (parsed.limit, parsed.read_bodies, parsed.dry_run, parsed.window_prefer) == (20, 0, False, "Pošta|Mail|Doruč")


def test_no_rows_writes_nothing_and_returns_1(tmp_path, monkeypatch, capsys):
    store = FakeStore()
    patch_store(monkeypatch, store)
    assert mail_sync.run("root", args_for(tmp_path), list_rows=lambda root: []) == 1
    assert "rows=0 new=0" in capsys.readouterr().out
    assert store.rows == [] and not (tmp_path / "mail.db").exists()


def test_phase_one_prints_counts_only(tmp_path, monkeypatch, capsys):
    store = FakeStore(known={"a"})
    patch_store(monkeypatch, store)
    calls = []
    code = mail_sync.run("root", args_for(tmp_path), list_rows=lambda root: rows_of("a", "b", "c"),
                         bodies=lambda *a: calls.append(a))
    out = capsys.readouterr().out
    assert code == 0 and out.strip() == "rows=3 new=2" and "text" not in out
    assert calls == [] and store.closed


def test_limit_cuts_the_rows(tmp_path, monkeypatch, capsys):
    patch_store(monkeypatch, FakeStore())
    mail_sync.run("root", args_for(tmp_path, limit=2), list_rows=lambda root: rows_of("a", "b", "c"))
    assert capsys.readouterr().out.strip() == "rows=2 new=2"


def test_dry_run_never_touches_the_db(tmp_path, monkeypatch, capsys):
    def boom(path):
        raise AssertionError("the archive must not be opened")

    monkeypatch.setattr(mail_sync.mail_store, "Store", boom)
    assert mail_sync.run("root", args_for(tmp_path, dry_run=True), list_rows=lambda root: rows_of("a")) == 0
    assert capsys.readouterr().out.strip() == "rows=1 new=1"


def test_dry_run_on_an_existing_db_adds_no_rows_and_stores_no_bodies(tmp_path, monkeypatch, capsys):
    (tmp_path / "mail.db").write_text("")
    store = FakeStore(known={"a"})
    patch_store(monkeypatch, store)
    seen = []
    mail_sync.run("root", args_for(tmp_path, dry_run=True, read_bodies=5), list_rows=lambda root: rows_of("a", "b"),
                  bodies=lambda root, args, st, ids: seen.append((st, ids)) or (len(ids), 0))
    assert capsys.readouterr().out.split() == ["rows=2", "new=1", "bodies=1", "stored=0"]
    assert seen == [(None, ["b"])] and store.rows == [] and store.closed


def test_read_bodies_asks_for_unknown_rows_up_to_n(tmp_path, monkeypatch, capsys):
    store = FakeStore(known={"a"})
    patch_store(monkeypatch, store)
    seen = []
    mail_sync.run("root", args_for(tmp_path, read_bodies=2), list_rows=lambda root: rows_of("a", "b", "c", "d"),
                  bodies=lambda root, args, st, ids: seen.append((st, ids)) or (2, 1))
    assert capsys.readouterr().out.split() == ["rows=4", "new=3", "bodies=2", "stored=1"]
    assert seen == [(store, ["b", "c"])]


def run_bodies(store, ids, *, panes, original: str | None = "orig", fail_select=()):
    """panes: row id -> messages shown one after another; the first read of a row is the stale pane check."""
    clock, selected = Clock(), []
    shown: dict[str, list] = {"msg": []}

    def select(element):
        if element in fail_select:
            raise RuntimeError("private text")
        selected.append(element)
        shown["msg"] = list(panes.get(element, []))

    def read(root, args, row_id):
        queue = shown["msg"] or []
        return queue.pop(0) if len(queue) > 1 else (queue[0] if queue else None)

    tried = mail_sync.read_bodies("root", argparse.Namespace(), store, ids, find=lambda root, rid: rid, select=select, read=read,
                                  selected=lambda root: original, sleep=clock.sleep, clock=clock)
    return tried, selected


def test_read_bodies_stores_and_restores_the_selection():
    store = FakeStore()
    tried, selected = run_bodies(store, ["a", "b"], panes={"a": [msg("one")], "b": [msg("two")]})
    assert tried == (2, 2)
    assert [m.subject for m in store.messages] == ["one", "two"]
    assert selected == ["a", "b", "orig"]


def test_stale_pane_is_not_taken_for_the_new_message():
    store = FakeStore()
    # the pane still shows the previous message (same text) for a while, then the new one
    tried, _ = run_bodies(store, ["a", "b"], panes={"a": [msg("one")], "b": [msg("one"), msg("two")]})
    assert tried == (2, 2)
    assert [m.subject for m in store.messages] == ["one", "two"]


def test_failure_and_timeout_are_counted_not_fatal(capsys):
    store = FakeStore()
    tried, selected = run_bodies(store, ["bad", "empty", "good"], panes={"empty": [msg("")], "good": [msg("ok")]},
                                 fail_select={"bad"})
    assert tried == (3, 1)
    assert [m.subject for m in store.messages] == ["ok"]
    assert selected[-1] == "orig"
    out = capsys.readouterr().out
    assert "RuntimeError" in out and "private text" not in out


def test_no_store_reads_but_stores_nothing():
    tried, _ = run_bodies(None, ["a"], panes={"a": [msg("one")]})
    assert tried == (1, 0)


def test_no_original_selection_means_nothing_to_restore():
    _, selected = run_bodies(FakeStore(), ["a"], panes={"a": [msg("one")]}, original=None)
    assert selected == ["a"]


def test_main_switches_view_and_announces_screen_reader(tmp_path, monkeypatch):
    log = []
    monkeypatch.setattr(mail_sync, "choose", lambda args: object())
    monkeypatch.setattr(mail_sync, "announce_screen_reader", lambda on=True: log.append(on))
    monkeypatch.setattr(mail_sync.mail_view, "ensure_mail_view", lambda root: log.append("ensure") or True)
    monkeypatch.setattr(mail_sync, "run", lambda root, args: log.append("run") or 0)
    assert mail_sync.main(["--db", str(tmp_path / "m.db")]) == 0
    assert log == [True, "ensure", "run", False]
