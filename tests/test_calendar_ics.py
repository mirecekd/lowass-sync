# tests/test_calendar_ics.py
"""Tests for lowass_sync.calendar.ics."""
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from lowass_sync.calendar.ics import escape_text, fold_line, to_ics, write_ics
from lowass_sync.calendar.model import Event

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def make_event(**kw) -> Event:
    base = {
        "title": "Weekly sync",
        "start": datetime(2026, 3, 30, 9, 0),
        "end": datetime(2026, 3, 30, 9, 30),
    }
    base.update(kw)
    return Event(**base)


def unfold(text: str) -> str:
    return text.replace("\r\n ", "")


def lines_of(text: str) -> list[str]:
    return unfold(text).split("\r\n")


def test_escape_text():
    assert escape_text("a\\b;c,d\ne") == "a\\\\b\\;c\\,d\\ne"
    assert escape_text("x\r\ny") == "x\\ny"


def test_crlf_line_endings():
    text = to_ics([make_event()], now=NOW)
    assert text.endswith("END:VCALENDAR\r\n")
    assert "\n" not in text.replace("\r\n", "")


def test_folding_czech_roundtrip():
    title = "Příliš žluťoučký kůň úpěl ďábelské ódy " * 6
    text = to_ics([make_event(title=title)], now=NOW)
    for physical in text.split("\r\n"):
        assert len(physical.encode("utf-8")) <= 75
    assert any(p.startswith(" ") for p in text.split("\r\n"))
    summary = next(x for x in lines_of(text) if x.startswith("SUMMARY:"))
    assert summary == "SUMMARY:" + title


def test_fold_line_never_splits_multibyte_char():
    line = "X:" + "ž" * 100
    folded = fold_line(line)
    for physical in folded.split("\r\n"):
        assert len(physical.encode("utf-8")) <= 75
        physical.encode("utf-8").decode("utf-8")
    assert unfold(folded) == line


def test_short_line_not_folded():
    assert fold_line("SUMMARY:short") == "SUMMARY:short"


def test_uid_stable_and_distinct():
    a = make_event()
    b = make_event(title="Other meeting")

    def uid(text: str) -> list[str]:
        return [x for x in lines_of(text) if x.startswith("UID:")]

    assert uid(to_ics([a], now=NOW)) == uid(to_ics([a], now=datetime(2030, 1, 1)))
    both = uid(to_ics([a, b], now=NOW))
    assert len(set(both)) == 2
    assert all(u.endswith("@lowass-sync") for u in both)


def test_declined_skipped():
    text = to_ics([make_event(), make_event(title="Nope", declined=True)], now=NOW)
    assert text.count("BEGIN:VEVENT") == 1
    assert "Nope" not in text


def test_free_is_transparent_and_busy_opaque():
    assert "TRANSP:TRANSPARENT" in to_ics([make_event(status="free")], now=NOW)
    assert "TRANSP:OPAQUE" in to_ics([make_event()], now=NOW)
    assert "TRANSP:OPAQUE" in to_ics([make_event(status="tentative")], now=NOW)


def test_tentative_status():
    assert "STATUS:TENTATIVE" in to_ics([make_event(status="tentative")], now=NOW)
    assert "STATUS:CONFIRMED" in to_ics([make_event()], now=NOW)


def test_empty_location_omitted():
    assert "LOCATION" not in to_ics([make_event()], now=NOW)
    text = to_ics([make_event(location="Room 1, Floor 2")], now=NOW)
    assert "LOCATION:Room 1\\, Floor 2" in text


def test_description_organizer_and_teams():
    text = to_ics([make_event(organizer="Jane Doe", teams=True)], now=NOW)
    assert "DESCRIPTION:Organizer: Jane Doe\\nTeams meeting" in unfold(text)
    assert "DESCRIPTION" not in to_ics([make_event()], now=NOW)


def test_datetime_properties():
    text = to_ics([make_event()], now=NOW)
    assert "DTSTAMP:20260102T030405Z" in text
    assert "DTSTART;TZID=Europe/Prague:20260330T090000" in text
    assert "DTEND;TZID=Europe/Prague:20260330T093000" in text


def test_vtimezone_for_prague_only():
    text = to_ics([make_event()], now=NOW)
    assert "BEGIN:VTIMEZONE" in text
    assert "TZID:Europe/Prague" in text
    assert "BYDAY=-1SU" in text
    assert "BEGIN:VTIMEZONE" not in to_ics([make_event()], tzid="UTC", now=NOW)


def test_empty_list_is_valid_calendar():
    lines = lines_of(to_ics([], now=NOW))
    assert lines[:5] == [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//lowass-sync//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    assert lines[-2:] == ["END:VCALENDAR", ""]
    assert "VEVENT" not in "\n".join(lines)


def test_write_ics_roundtrip(tmp_path):
    events = [make_event(title="Schůzka; porada, č. 1", location="Zasedačka")]
    path = tmp_path / "out.ics"
    write_ics(events, path, now=NOW)
    data = path.read_bytes()
    assert data == to_ics(events, now=NOW).encode("utf-8")
    assert b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")
    assert "Schůzka\\; porada\\, č. 1" in unfold(data.decode("utf-8"))


def test_icalendar_parses_output():
    icalendar = pytest.importorskip("icalendar")
    events = [make_event(organizer="Jane Doe"), replace(make_event(), title="B")]
    cal = icalendar.Calendar.from_ical(to_ics(events, now=NOW))
    assert len(cal.walk("VEVENT")) == 2
