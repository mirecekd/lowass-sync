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


@pytest.mark.parametrize("argv", [
    ["--gcal-calendar", "cal-id", "--gcal-key", "fake-key.json", "--gcal-oauth", "fake-client.json"],
    ["--gcal-calendar", "cal-id"],
    ["--gcal-oauth", "fake-client.json"],
    ["--gcal-list"],
    ["--gcal-list", "--gcal-key", "fake-key.json", "--gcal-oauth", "fake-client.json"],
])
def test_parse_rejects_invalid_google_auth_combinations(argv):
    with pytest.raises(SystemExit):
        outlook_sync.parse(argv)


def test_parse_oauth_sync_uses_default_token(tmp_path):
    args = outlook_sync.parse(["--gcal-calendar", "cal-id", "--gcal-oauth", "fake-client.json"])
    assert args.gcal_key is None and args.gcal_oauth == "fake-client.json"
    assert args.gcal_token.endswith("gcal-token.json") and ".lowass-sync" in args.gcal_token
    custom = str(tmp_path / "custom.json")
    assert outlook_sync.parse(["--gcal-calendar", "c", "--gcal-oauth", "f", "--gcal-token", custom]).gcal_token == custom


@pytest.mark.parametrize("auth_option", ["--gcal-oauth", "--gcal-key"])
def test_parse_gcal_list_needs_only_one_auth_option(auth_option):
    args = outlook_sync.parse(["--gcal-list", auth_option, "fake-file.json"])
    assert args.gcal_list is True and args.gcal_calendar is None and args.out is None


def test_gcal_list_prints_calendars_without_touching_outlook(monkeypatch, capsys):
    def no_outlook(args):
        raise AssertionError("Outlook must not be touched")

    monkeypatch.setattr(outlook_sync, "choose", no_outlook)
    monkeypatch.setattr(outlook_sync, "list_google_calendars", lambda args: ["id-1\tFake calendar"])
    assert outlook_sync.main(["--gcal-list", "--gcal-oauth", "fake-client.json"]) == 0
    assert capsys.readouterr().out == "id-1\tFake calendar\n"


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


def test_cached_token_replaces_client_secret(tmp_path):
    token = tmp_path / "token.json"
    token.write_text("{}", encoding="utf-8")
    args = outlook_sync.parse(["--gcal-calendar", "cal@group", "--gcal-token", str(token), "--dry-run"])
    assert args.gcal_oauth is None and args.gcal_calendar == "cal@group"


def test_no_token_and_no_secret_is_refused(tmp_path):
    import pytest

    with pytest.raises(SystemExit):
        outlook_sync.parse(["--gcal-calendar", "cal@group", "--gcal-token", str(tmp_path / "missing.json")])


def test_restored_if_minimized_is_a_noop_without_windows():
    from lowass_sync.uia.pywinauto_reader import restored_if_minimized

    with restored_if_minimized(123, True) as restored:
        assert restored is False


def test_restore_minimized_option():
    assert outlook_sync.parse(["--out", "x.ics", "--restore-minimized"]).restore_minimized is True


def test_diag_needs_no_out():
    assert outlook_sync.parse(["--diag"]).diag is True


def test_weeks_default_is_zero_and_accepts_the_range():
    assert outlook_sync.parse(["--out", "x.ics"]).weeks == 0
    assert outlook_sync.parse(["--out", "x.ics", "--weeks", "8"]).weeks == 8


@pytest.mark.parametrize("value", ["9", "-1"])
def test_weeks_outside_range_is_refused(value):
    with pytest.raises(SystemExit):
        outlook_sync.parse(["--out", "x.ics", "--weeks", value])


def test_sync_google_uses_the_given_window(monkeypatch):
    seen = {}
    monkeypatch.setattr(outlook_sync, "sync_to_google", lambda events, window, args: seen.setdefault("window", window))
    args = outlook_sync.parse(["--gcal-calendar", "cal-id", "--gcal-key", "fake-key.json"])
    outlook_sync.sync_google([fake_event("Fake review", day=24)], args, (date(2026, 11, 23), date(2026, 12, 6)))
    assert seen["window"] == (date(2026, 11, 23), date(2026, 12, 6))


def test_prefer_window_defaults_to_the_calendar_and_can_be_changed():
    assert outlook_sync.parse(["--out", "x.ics"]).window_prefer == "Kalend|Calendar"
    assert outlook_sync.parse(["--out", "x.ics", "--prefer-window", "Fake"]).window_prefer == "Fake"
    assert outlook_sync.parse(["--out", "x.ics"]).window is None
