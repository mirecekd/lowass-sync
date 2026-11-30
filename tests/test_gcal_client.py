# tests/test_gcal_client.py
import sys
from argparse import Namespace
from datetime import date, datetime

import pytest

from lowass_sync.calendar.model import Event
from lowass_sync.gcal import client as client_module
from lowass_sync.gcal import run as run_module
from lowass_sync.gcal.client import GCalendar
from lowass_sync.gcal.plan import SyncPlan, SyncRefused


class FakeHttpError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.resp = type("Resp", (), {"status": status})()


class FakeRequest:
    def __init__(self, results: list) -> None:
        self.results = results
        self.calls = 0

    def execute(self):
        result = self.results[min(self.calls, len(self.results) - 1)]
        self.calls += 1
        if isinstance(result, Exception):
            raise result
        return result


class FakeEvents:
    """Stands for service.events(): records every call; the results of one method are queued in one request."""

    def __init__(self, **results: list) -> None:
        self.results = results
        self.log: list[tuple[str, dict]] = []
        self.requests_by_name: dict[str, FakeRequest] = {}

    def _call(self, name: str, kwargs: dict) -> FakeRequest:
        self.log.append((name, kwargs))
        return self.requests_by_name.setdefault(name, FakeRequest(self.results.get(name, [{}])))

    def list(self, **kwargs):
        return self._call("list", kwargs)

    def insert(self, **kwargs):
        return self._call("insert", kwargs)

    def patch(self, **kwargs):
        return self._call("patch", kwargs)

    def delete(self, **kwargs):
        return self._call("delete", kwargs)


class FakeService:
    def __init__(self, **results: list) -> None:
        self.fake_events = FakeEvents(**results)

    def events(self) -> FakeEvents:
        return self.fake_events

    def calendarList(self) -> FakeEvents:
        return self.fake_events


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(client_module.time, "sleep", lambda seconds: None)


def make_calendar(**results: list) -> tuple[GCalendar, FakeEvents]:
    service = FakeService(**results)
    return GCalendar("cal-id", "unused-key.json", service=service), service.fake_events


def test_list_managed_follows_pagination():
    pages = [{"items": [{"id": "a"}], "nextPageToken": "t2"}, {"items": [{"id": "b"}]}]
    cal, events = make_calendar(list=pages)
    found = cal.list_managed(date(2026, 11, 24), date(2026, 11, 25))
    assert [e["id"] for e in found] == ["a", "b"]
    first, second = (kwargs for _, kwargs in events.log)
    assert first["privateExtendedProperty"] == "lowass=1" and first["calendarId"] == "cal-id"
    assert first["singleEvents"] is True and first["showDeleted"] is False
    assert first["timeMin"].startswith("2026-11-24T00:00:00") and first["timeMax"].startswith("2026-11-26T00:00:00")
    assert first["pageToken"] is None and second["pageToken"] == "t2"


def test_write_retries_on_503_then_succeeds():
    cal, events = make_calendar(insert=[FakeHttpError(503), {"id": "x"}])
    cal.insert({"summary": "s"})
    assert events.requests_by_name["insert"].calls == 2


def test_write_retries_on_429_and_gives_up_after_three_attempts():
    cal, events = make_calendar(delete=[FakeHttpError(429)])
    with pytest.raises(FakeHttpError):
        cal.delete("e1")
    assert events.requests_by_name["delete"].calls == 3


def test_write_does_not_retry_on_403():
    cal, events = make_calendar(patch=[FakeHttpError(403)])
    with pytest.raises(FakeHttpError):
        cal.patch("e1", {})
    assert events.requests_by_name["patch"].calls == 1


def test_missing_google_libraries_give_install_hint(monkeypatch):
    monkeypatch.setitem(sys.modules, "google.oauth2.service_account", None)
    with pytest.raises(SystemExit, match="pip install google-api-python-client google-auth"):
        GCalendar("cal-id", "unused-key.json")


def test_list_calendars_follows_pagination():
    pages = [{"items": [{"id": "a", "summary": "Fake one"}], "nextPageToken": "t2"}, {"items": [{"id": "b"}]}]
    cal, events = make_calendar(list=pages)
    assert cal.list_calendars() == [("a", "Fake one"), ("b", "")]
    assert [kwargs["pageToken"] for _, kwargs in events.log] == [None, "t2"]


def test_oauth_client_builds_service_from_user_credentials(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setitem(sys.modules, "google.oauth2.service_account", type("M", (), {"Credentials": object}))
    monkeypatch.setitem(sys.modules, "googleapiclient.discovery", type("M", (), {
        "build": staticmethod(lambda *a, **kw: seen.update(credentials=kw["credentials"]) or FakeService())}))
    monkeypatch.setattr(client_module, "credentials_from_oauth", lambda client, token: f"creds:{client}:{token}")
    cache = str(tmp_path / "cache.json")
    GCalendar("cal-id", oauth_client="fake-client.json", token_file=cache)
    assert seen["credentials"] == f"creds:fake-client.json:{cache}"


PLAN = SyncPlan(insert=[{"summary": "n1"}, {"summary": "n2"}], patch=[("e1", {"summary": "p"})], delete=["e2"], unchanged=4)


def test_apply_plan_writes_and_counts():
    cal, events = make_calendar()
    assert run_module.apply_plan(cal, PLAN) == "2 inserted, 1 patched, 1 deleted, 4 unchanged"
    assert [name for name, _ in events.log] == ["insert", "insert", "patch", "delete"]
    assert events.log[2][1]["eventId"] == "e1" and events.log[3][1]["eventId"] == "e2"


def test_apply_plan_dry_run_writes_nothing():
    cal, events = make_calendar()
    summary = run_module.apply_plan(cal, PLAN, dry_run=True)
    assert summary.startswith("dry run: would") and "2 inserted" in summary
    assert events.log == []


def test_sync_to_google_turns_refusal_into_exit(monkeypatch):
    def refuse(*args, **kwargs):
        raise SyncRefused("too many deletes")

    monkeypatch.setattr(run_module, "make_plan", refuse)
    cal, _ = make_calendar(list=[{"items": []}])
    args = Namespace(max_delete=10, tzid="Europe/Prague", dry_run=False)
    event = Event("Fake review", datetime(2026, 11, 24, 9), datetime(2026, 11, 24, 10))
    with pytest.raises(SystemExit, match="too many deletes"):
        run_module.sync_to_google([event], (date(2026, 11, 24), date(2026, 11, 24)), args, cal=cal)
