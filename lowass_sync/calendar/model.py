# lowass_sync/calendar/model.py
"""The calendar event shared by the Outlook parser and the ICS writer."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Event:
    title: str
    start: datetime  # naive local time (the UI shows local time)
    end: datetime  # all-day: start is midnight of the day, end midnight of the next day
    location: str = ""
    organizer: str = ""
    status: str = "busy"  # busy | free | tentative
    declined: bool = False
    teams: bool = False
    recurring: bool = False
    all_day: bool = False
