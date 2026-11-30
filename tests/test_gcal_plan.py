# tests/test_gcal_plan.py
from datetime import date, datetime

import pytest

from lowass_sync.calendar.ics import event_uid
from lowass_sync.calendar.model import Event
from lowass_sync.gcal.plan import SyncRefused, event_body, make_plan

WINDOW = (date(2026, 11, 1), date(2026, 11, 30))


def make_event(title="Fake standup", day=10, **kwargs) -> Event:
    return Event(title, datetime(2026, 11, day, 9, 0), datetime(2026, 11, day, 9, 30), **kwargs)


def remote_of(event: Event, gid="g1", **changes) -> dict:
    body = event_body(event)
    body["id"] = gid
    body.update(changes)
    return body


def test_body_fields():
    body = event_body(make_event(location="Room 1", organizer="Jane Fake", teams=True))
    assert body["summary"] == "Fake standup"
    assert body["location"] == "Room 1"
    assert body["description"] == "Organizer: Jane Fake\nTeams meeting"
    assert body["start"] == {"dateTime": "2026-11-10T09:00:00", "timeZone": "Europe/Prague"}
    assert body["end"] == {"dateTime": "2026-11-10T09:30:00", "timeZone": "Europe/Prague"}
    assert body["transparency"] == "opaque"
    assert body["status"] == "confirmed"
    assert body["reminders"] == {"useDefault": False}


def test_body_without_location_omits_key():
    assert "location" not in event_body(make_event())


def test_body_private_properties():
    event = make_event()
    private = event_body(event)["extendedProperties"]["private"]
    assert private == {"lowass": "1", "uid": event_uid(event)}


def test_body_free_is_transparent():
    assert event_body(make_event(status="free"))["transparency"] == "transparent"


def test_body_tentative():
    body = event_body(make_event(status="tentative"))
    assert body["status"] == "tentative"
    assert body["transparency"] == "opaque"


def test_insert_missing_remote():
    event = make_event()
    plan = make_plan([event], [], WINDOW)
    assert plan.insert == [event_body(event)]
    assert plan.patch == [] and plan.delete == [] and plan.unchanged == 0


def test_unchanged_when_same_content():
    event = make_event(location="Room 1")
    plan = make_plan([event], [remote_of(event)], WINDOW)
    assert plan.unchanged == 1
    assert plan.insert == [] and plan.patch == [] and plan.delete == []


def test_patch_when_content_differs():
    event = make_event(location="Room 1")
    plan = make_plan([event], [remote_of(event, location="Room 2")], WINDOW)
    assert plan.patch == [("g1", event_body(event))]
    assert plan.insert == [] and plan.unchanged == 0


def test_delete_managed_not_desired_in_window():
    keep, gone = make_event(), make_event("Fake review", day=12)
    plan = make_plan([keep], [remote_of(keep), remote_of(gone, "g2")], WINDOW)
    assert plan.delete == ["g2"]
    assert plan.unchanged == 1


def test_outside_window_not_deleted():
    keep, old = make_event(), make_event("Fake old", day=1)
    old_remote = remote_of(old, "g2")
    old_remote["start"] = {"dateTime": "2026-10-31T09:00:00", "timeZone": "Europe/Prague"}
    plan = make_plan([keep], [remote_of(keep), old_remote], WINDOW)
    assert plan.delete == []


def test_window_bounds_inclusive():
    keep = make_event()
    first, last = make_event("Fake first", day=1), make_event("Fake last", day=30)
    plan = make_plan([keep], [remote_of(first, "g2"), remote_of(last, "g3")], WINDOW)
    assert plan.delete == ["g2", "g3"]


def test_empty_desired_refused():
    with pytest.raises(SyncRefused, match="no desired events"):
        make_plan([], [remote_of(make_event())], WINDOW)


def test_too_many_deletes_refused():
    keep = make_event()
    stale = [remote_of(make_event(f"Fake {n}", day=11), f"g{n}") for n in range(3)]
    with pytest.raises(SyncRefused, match="3 deletes"):
        make_plan([keep], stale, WINDOW, max_delete=2)
    assert make_plan([keep], stale, WINDOW, max_delete=3).delete == ["g0", "g1", "g2"]


def test_duplicate_desired_collapsed():
    event = make_event()
    plan = make_plan([event, make_event()], [], WINDOW)
    assert len(plan.insert) == 1


def test_cancelled_remote_is_inserted_again():
    event = make_event()
    plan = make_plan([event], [remote_of(event, status="cancelled")], WINDOW)
    assert plan.insert == [event_body(event)]
    assert plan.unchanged == 0


def test_cancelled_remote_not_deleted():
    keep, gone = make_event(), make_event("Fake review", day=12)
    plan = make_plan([keep], [remote_of(gone, "g2", status="cancelled")], WINDOW)
    assert plan.delete == []


def test_offset_form_remote_start_is_unchanged():
    event = make_event()
    remote = remote_of(event)
    remote["start"] = {"dateTime": "2026-11-10T09:00:00+01:00", "timeZone": "Europe/Prague"}
    remote["end"] = {"dateTime": "2026-11-10T09:30:00+01:00", "timeZone": "Europe/Prague"}
    plan = make_plan([event], [remote], WINDOW)
    assert plan.unchanged == 1 and plan.patch == []


def test_other_timezone_remote_is_patched():
    event = make_event()
    remote = remote_of(event)
    remote["start"] = {"dateTime": "2026-11-10T09:00:00+00:00", "timeZone": "UTC"}
    plan = make_plan([event], [remote], WINDOW)
    assert [gid for gid, _ in plan.patch] == ["g1"]


def test_remote_without_default_fields_is_unchanged():
    # Google leaves out transparency=opaque and returns an offset-form start
    from datetime import date, datetime

    from lowass_sync.calendar.model import Event
    from lowass_sync.gcal.plan import event_body, make_plan

    event = Event(title="Fake sync", start=datetime(2026, 11, 30, 9, 45), end=datetime(2026, 11, 30, 10, 0))
    remote = event_body(event)
    del remote["transparency"]
    remote["id"] = "abc"
    remote["start"] = {"dateTime": "2026-11-30T09:45:00+01:00", "timeZone": "Europe/Prague"}
    remote["end"] = {"dateTime": "2026-11-30T10:00:00+01:00", "timeZone": "Europe/Prague"}
    plan = make_plan([event], [remote], (date(2026, 11, 30), date(2026, 11, 30)))
    assert plan.unchanged == 1 and not plan.patch and not plan.insert
