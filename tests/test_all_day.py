# tests/test_all_day.py
"""All-day events: name parsing, button detection, day filter, ICS and Google body. Fake data only."""
from datetime import date, datetime

from lowass_sync.calendar.ics import event_uid, to_ics
from lowass_sync.calendar.model import Event
from lowass_sync.calendar.outlook import filter_day, is_event_button, parse_events
from lowass_sync.calendar.outlook_name import parse_name
from lowass_sync.gcal.plan import event_body, make_plan
from lowass_sync.uia.tree import Node

SAMPLE = "Fake holiday, celodenní událost, úterý, 8. prosinec 2026, Free"
DAY = date(2026, 12, 8)
WINDOW = (date(2026, 12, 1), date(2026, 12, 31))
KNOWN_TIMED_UID = "9037f6d74cc211cc811c0d77714ae71222f82606@lowass-sync"  # computed before all-day support existed


def node(control_type: str, name: str, depth: int, class_name: str = "", automation_id: str = "") -> Node:
    return Node(control_type, name, automation_id, class_name, (0, 0, 1, 1), f"{control_type}[{depth}]", depth, "enabled")


def holiday(**changes) -> Event:
    base = {"title": "Fake holiday", "start": datetime(2026, 12, 8), "end": datetime(2026, 12, 9), "status": "free", "all_day": True}
    return Event(**{**base, **changes})


def test_parse_sample_line():
    event = parse_name(SAMPLE)
    assert event is not None
    assert event == holiday()
    assert (event.start, event.end) == (datetime(2026, 12, 8), datetime(2026, 12, 9))


def test_parse_with_location_teams_organizer():
    event = parse_name(
        "Fake, workshop, celodenní událost, úterý, 8. prosince 2026, Room 1, Microsoft Teams Meeting, Od: Fake, Jane, Busy"
    )
    assert event == holiday(title="Fake, workshop", location="Room 1", organizer="Fake, Jane", status="busy", teams=True)


def test_parse_declined_english_and_recurring():
    declined = parse_name("Odmítnuto: Fake holiday, celodenní událost, úterý, 8. prosince 2026, Tentative")
    assert declined == holiday(declined=True, status="tentative")
    english = parse_name("Fake holiday, All day event, Tuesday, 8. December 2026, Free")
    assert english == holiday()
    assert parse_name("Fake holiday, all-day event, Tuesday, 8. December 2026, Free") == holiday()
    recurring = parse_name("Fake holiday, celodenní událost, úterý, 8. prosince 2026, Free, Opakovaná událost")
    assert recurring == holiday(recurring=True)


def test_timed_title_imitating_all_day_anchor_stays_timed():
    event = parse_name("Fake, celodenní událost, úterý, 1. prosince 2026, 9:00 do 9:30, úterý, 8. prosince 2026, Busy")
    assert event is not None and not event.all_day and event.start == datetime(2026, 12, 8, 9, 0)


def test_unknown_all_day_wording_is_skipped():
    assert parse_name("Fake trip, celodenní událost, 8. prosince 2026 - 10. prosince 2026, Free") is None
    assert parse_name("Fake holiday, celodenní událost, úterý, 31. listopadu 2026, Free") is None


def test_button_outside_the_grid_is_accepted_only_for_all_day():
    button = node("Button", SAMPLE, 3, class_name="root-1 content-55")
    assert is_event_button(button, [node("Group", "", 1, class_name="allDayRow")])
    assert not is_event_button(node("Button", "Fake, 9:00 do 9:30, úterý, 8. prosince 2026, Busy", 3, class_name="content-55"), [])
    assert not is_event_button(node("Button", "Nový den", 3, class_name="content-55"), [])
    assert not is_event_button(node("Button", SAMPLE, 3, class_name="other"), [])
    assert not is_event_button(node("Group", SAMPLE, 3, class_name="content-55"), [])
    nodes = [node("Window", "Fake Calendar", 0), node("Group", "", 1, class_name="allDayRow"),
             node("Button", SAMPLE, 2, class_name="content-55")]
    assert parse_events(nodes) == [holiday()]


def test_filter_day_all_day_belongs_to_its_day_only():
    events = [holiday()]
    assert filter_day(events, DAY) == events
    assert filter_day(events, date(2026, 12, 9)) == []
    assert filter_day(events, date(2026, 12, 7)) == []


def test_ics_uses_value_date_without_tzid():
    text = to_ics([holiday()], now=datetime(2026, 1, 2, 3, 4, 5)).replace("\r\n ", "")
    lines = text.split("\r\n")
    assert "DTSTART;VALUE=DATE:20261208" in lines and "DTEND;VALUE=DATE:20261209" in lines
    assert not any(line.startswith("DTSTART;TZID") for line in lines)
    assert "TRANSP:TRANSPARENT" in lines


def test_uid_of_timed_event_is_unchanged_and_all_day_differs():
    timed = Event("Fake standup", datetime(2026, 12, 8, 9, 0), datetime(2026, 12, 8, 9, 30))
    assert event_uid(timed) == KNOWN_TIMED_UID
    midnight = Event("Fake holiday", datetime(2026, 12, 8), datetime(2026, 12, 9))
    assert event_uid(holiday()) != event_uid(midnight)


def test_gcal_body_uses_date_form():
    body = event_body(holiday())
    assert body["start"] == {"date": "2026-12-08"} and body["end"] == {"date": "2026-12-09"}
    assert body["transparency"] == "transparent" and body["status"] == "confirmed"
    assert body["extendedProperties"]["private"]["uid"] == event_uid(holiday())


def test_plan_is_unchanged_when_remote_has_date_form():
    remote = event_body(holiday())
    remote["id"] = "g1"
    plan = make_plan([holiday()], [remote], WINDOW)
    assert (plan.insert, plan.patch, plan.delete, plan.unchanged) == ([], [], [], 1)


def test_plan_patches_when_all_day_date_moves_or_becomes_timed():
    remote = event_body(holiday())
    remote["id"] = "g1"
    remote["start"] = {"date": "2026-12-07"}
    assert [gid for gid, _ in make_plan([holiday()], [remote], WINDOW).patch] == ["g1"]
    remote["start"] = {"dateTime": "2026-12-08T00:00:00+01:00", "timeZone": "Europe/Prague"}
    assert [gid for gid, _ in make_plan([holiday()], [remote], WINDOW).patch] == ["g1"]
