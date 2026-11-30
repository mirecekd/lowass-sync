# lowass_sync/calendar/ics.py
"""Serialize calendar events to an RFC 5545 iCalendar document."""
from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from lowass_sync.calendar.model import Event

PRAGUE_TZID = "Europe/Prague"

# Hand-written zone: CET/CEST with the EU rule (last Sunday of March/October).
_PRAGUE_VTIMEZONE = [
    "BEGIN:VTIMEZONE",
    "TZID:Europe/Prague",
    "BEGIN:STANDARD",
    "DTSTART:19701025T030000",
    "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU",
    "TZOFFSETFROM:+0200",
    "TZOFFSETTO:+0100",
    "TZNAME:CET",
    "END:STANDARD",
    "BEGIN:DAYLIGHT",
    "DTSTART:19700329T020000",
    "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU",
    "TZOFFSETFROM:+0100",
    "TZOFFSETTO:+0200",
    "TZNAME:CEST",
    "END:DAYLIGHT",
    "END:VTIMEZONE",
]

_FOLD_LIMIT = 75  # octets per physical line, excluding CRLF


def escape_text(value: str) -> str:
    """Escape an RFC 5545 TEXT value."""
    value = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return value.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def fold_line(line: str) -> str:
    """Fold a content line at 75 octets without splitting a UTF-8 character."""
    parts: list[str] = []
    current = ""
    size = 0
    limit = _FOLD_LIMIT
    for char in line:
        char_size = len(char.encode("utf-8"))
        if size + char_size > limit:
            parts.append(current)
            current, size = "", 0
            limit = _FOLD_LIMIT - 1  # continuation lines start with a space
        current += char
        size += char_size
    parts.append(current)
    return "\r\n ".join(parts)


def event_uid(event: Event) -> str:
    """Stable (non-security) UID so re-importing updates the event instead of duplicating it."""
    key = f"{event.title}|{event.start.isoformat()}|{event.end.isoformat()}"
    if event.all_day:
        key += "|allday"  # timed events keep the original key: their UIDs already live in Google Calendar
    return hashlib.sha1(key.encode("utf-8"), usedforsecurity=False).hexdigest() + "@lowass-sync"


def _local(moment: datetime) -> str:
    return moment.strftime("%Y%m%dT%H%M%S")


def _date(moment: datetime) -> str:
    return moment.strftime("%Y%m%d")


def _description(event: Event) -> str:
    lines = []
    if event.organizer:
        lines.append(f"Organizer: {event.organizer}")
    if event.teams:
        lines.append("Teams meeting")
    return "\n".join(lines)


def _vevent(event: Event, tzid: str, stamp: str) -> list[str]:
    if event.all_day:
        when = [f"DTSTART;VALUE=DATE:{_date(event.start)}", f"DTEND;VALUE=DATE:{_date(event.end)}"]
    else:
        when = [f"DTSTART;TZID={tzid}:{_local(event.start)}", f"DTEND;TZID={tzid}:{_local(event.end)}"]
    lines = [
        "BEGIN:VEVENT",
        f"UID:{event_uid(event)}",
        f"DTSTAMP:{stamp}",
        *when,
        f"SUMMARY:{escape_text(event.title)}",
    ]
    if event.location:
        lines.append(f"LOCATION:{escape_text(event.location)}")
    description = _description(event)
    if description:
        lines.append(f"DESCRIPTION:{escape_text(description)}")
    lines.append("TRANSP:TRANSPARENT" if event.status == "free" else "TRANSP:OPAQUE")
    lines.append("STATUS:TENTATIVE" if event.status == "tentative" else "STATUS:CONFIRMED")
    lines.append("END:VEVENT")
    return lines


def to_ics(
    events: list[Event],
    tzid: str = PRAGUE_TZID,
    now: datetime | None = None,
) -> str:
    """Build a VCALENDAR string (CRLF line endings); declined events are skipped."""
    moment = now if now is not None else datetime.now(UTC)
    if moment.tzinfo is not None:
        moment = moment.astimezone(UTC)
    stamp = _local(moment) + "Z"

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//lowass-sync//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    if tzid == PRAGUE_TZID:
        lines.extend(_PRAGUE_VTIMEZONE)
    for event in events:
        if not event.declined:
            lines.extend(_vevent(event, tzid, stamp))
    lines.append("END:VCALENDAR")
    return "".join(fold_line(line) + "\r\n" for line in lines)


def write_ics(events: list[Event], path: str | Path, **kwargs) -> None:
    """Write the calendar as UTF-8 bytes, keeping CRLF intact."""
    Path(path).write_bytes(to_ics(events, **kwargs).encode("utf-8"))
