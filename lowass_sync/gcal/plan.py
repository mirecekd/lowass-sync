# lowass_sync/gcal/plan.py
"""Pure diff between desired Outlook events and managed Google Calendar events."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from lowass_sync.calendar.ics import PRAGUE_TZID, event_uid
from lowass_sync.calendar.model import Event

_WALL_CLOCK_LENGTH = len("YYYY-MM-DDTHH:MM:SS")
_API_DEFAULTS = {"transparency": "opaque", "status": "confirmed"}  # Google omits a field that has its default value


@dataclass(frozen=True)
class SyncPlan:
    insert: list[dict]  # Google event bodies to create
    patch: list[tuple[str, dict]]  # (google event id, body) for changed managed events
    delete: list[str]  # google event ids
    unchanged: int


class SyncRefused(ValueError):
    """The plan looks unsafe (e.g. Outlook returned nothing) and must not be applied."""


def _description(event: Event) -> str:
    lines = []
    if event.organizer:
        lines.append(f"Organizer: {event.organizer}")
    if event.teams:
        lines.append("Teams meeting")
    return "\n".join(lines)


def event_body(event: Event, tzid: str = PRAGUE_TZID) -> dict:
    """Build a Google Calendar API v3 event resource for a mirrored Outlook event."""
    body: dict = {"summary": event.title}
    if event.location:
        body["location"] = event.location
    description = _description(event)
    if description:
        body["description"] = description
    if event.all_day:
        body["start"] = {"date": event.start.strftime("%Y-%m-%d")}
        body["end"] = {"date": event.end.strftime("%Y-%m-%d")}  # exclusive: the next day
    else:
        body["start"] = {"dateTime": event.start.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": tzid}
        body["end"] = {"dateTime": event.end.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": tzid}
    body["transparency"] = "transparent" if event.status == "free" else "opaque"
    body["status"] = "tentative" if event.status == "tentative" else "confirmed"
    body["reminders"] = {"useDefault": False}  # no popups for mirrored meetings
    body["extendedProperties"] = {"private": {"lowass": "1", "uid": event_uid(event)}}
    return body


def _moment(value: dict) -> tuple[str, str, str]:
    """Wall-clock part (offset dropped), zone and date (all-day form) of a Google start/end object."""
    return value.get("dateTime", "")[:_WALL_CLOCK_LENGTH], value.get("timeZone", ""), value.get("date", "")


def _same_content(body: dict, remote: dict) -> bool:
    for key in ("summary", "location", "description", "transparency", "status"):
        if body.get(key, _API_DEFAULTS.get(key, "")) != remote.get(key, _API_DEFAULTS.get(key, "")):
            return False
    return all(_moment(body[key]) == _moment(remote.get(key, {})) for key in ("start", "end"))


def _start_day(remote: dict) -> date | None:
    start = remote.get("start", {})
    text = start.get("dateTime") or start.get("date")
    return date.fromisoformat(text[:10]) if text else None


def _private_uid(remote: dict) -> str:
    return remote.get("extendedProperties", {}).get("private", {}).get("uid", "")


def make_plan(
    desired: list[Event],
    remote: list[dict],
    window: tuple[date, date],
    max_delete: int = 10,
    tzid: str = PRAGUE_TZID,
) -> SyncPlan:
    """Diff desired events against managed remote events; window is (first_day, last_day)."""
    if not desired:
        raise SyncRefused("no desired events; refusing to sync (is Outlook asleep?)")

    wanted: dict[str, dict] = {}
    for event in desired:
        wanted.setdefault(event_uid(event), event_body(event, tzid))

    # Cancelled events count as absent: ids are server generated, so a cancelled
    # id is never reused for insert; a desired event is simply inserted again.
    managed = {
        uid: item
        for item in remote
        if item.get("status") != "cancelled" and (uid := _private_uid(item))
    }

    first_day, last_day = window
    insert = [body for uid, body in wanted.items() if uid not in managed]
    patch: list[tuple[str, dict]] = []
    unchanged = 0
    for uid, body in wanted.items():
        item = managed.get(uid)
        if item is None:
            continue
        if _same_content(body, item):
            unchanged += 1
        else:
            patch.append((item["id"], body))
    delete = [
        item["id"]
        for uid, item in managed.items()
        if uid not in wanted and (day := _start_day(item)) is not None and first_day <= day <= last_day
    ]
    if len(delete) > max_delete:
        raise SyncRefused(f"{len(delete)} deletes exceed the limit of {max_delete}; refusing to sync")
    return SyncPlan(insert=insert, patch=patch, delete=delete, unchanged=unchanged)
