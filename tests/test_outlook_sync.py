# tests/test_outlook_sync.py
from lowass_sync import outlook_sync


def test_parse_defaults():
    args = outlook_sync.parse(["--out", "x.ics"])
    assert args.process == "olk.exe" and args.list_windows is False and args.pid is None and args.date is None


def test_parse_date():
    assert outlook_sync.parse(["--out", "x.ics", "--date", "2026-11-24"]).date.day == 24
