# tests/test_outlook_sync.py
from datetime import date, datetime

import pytest

from lowass_sync import outlook_sync
from lowass_sync.calendar.model import Event


def test_parse_defaults():
    args = outlook_sync.parse(["--out", "x.ics"])
    assert args.process == "olk.exe" and args.list_windows is False and args.pid is None and args.date is None


def test_parse_date():
    assert outlook_sync.parse(["--out", "x.ics", "--date", "2026-11-24"]).date.day == 24


def fake_event(title, day=24, declined=False):
    return Event(title, datetime(2026, 11, day, 9), datetime(2026, 11, day, 10), declined=declined)


def test_parse_google_options():
    args = outlook_sync.parse(["--gcal-calendar", "cal-id", "--gcal-key", "fake-key.json", "--dry-run", "--exclude", "lunch", "--max-delete", "3"])
    assert args.out is None and args.dry_run is True and args.max_delete == 3
    assert args.exclude.search("Team LUNCH")


def test_parse_google_defaults():
    args = outlook_sync.parse(["--gcal-calendar", "cal-id", "--gcal-key", "fake-key.json"])
    assert args.dry_run is False and args.max_delete == 10 and args.exclude is None


@pytest.mark.parametrize("argv", [["--gcal-calendar", "cal-id"], ["--gcal-key", "fake-key.json"], [], ["--dry-run"]])
def test_parse_rejects_incomplete_options(argv):
    with pytest.raises(SystemExit):
        outlook_sync.parse(argv)


def test_drop_excluded_is_case_insensitive_search_on_title():
    events = [fake_event("Fake Lunch break"), fake_event("Fake review")]
    args = outlook_sync.parse(["--out", "x.ics", "--exclude", "^fake lunch"])
    assert [e.title for e in outlook_sync.drop_excluded(events, args.exclude)] == ["Fake review"]
    assert outlook_sync.drop_excluded(events, None) == events


def test_sync_google_window_uses_all_events_and_drops_declined_and_excluded(monkeypatch, capsys):
    seen = {}

    def fake_sync(events, window, args):
        seen["events"], seen["window"] = events, window
        return "summary line"

    monkeypatch.setattr(outlook_sync, "sync_to_google", fake_sync)
    args = outlook_sync.parse(["--gcal-calendar", "cal-id", "--gcal-key", "fake-key.json", "--exclude", "placeholder"])
    events = [fake_event("Fake placeholder", day=20), fake_event("Fake review", day=24), fake_event("Fake declined", day=26, declined=True)]
    outlook_sync.sync_google(events, args)
    assert [e.title for e in seen["events"]] == ["Fake review"]
    assert seen["window"] == (date(2026, 11, 20), date(2026, 11, 26))
    out = capsys.readouterr().out
    assert "summary line" in out and "Fake review" not in out


def test_sync_google_refuses_without_events():
    args = outlook_sync.parse(["--gcal-calendar", "cal-id", "--gcal-key", "fake-key.json"])
    with pytest.raises(SystemExit, match="no events"):
        outlook_sync.sync_google([], args)
