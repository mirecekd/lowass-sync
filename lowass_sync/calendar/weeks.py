# lowass_sync/calendar/weeks.py
"""Week navigation facts of the new Outlook calendar (pure text, no UI Automation): the 'go to next/previous week' buttons
are named like 'Přejít na další týden: 07. – 13. prosinec 2026'; the range after the colon is the NEXT/PREVIOUS week, so
the visible week lies between them (7-day steps)."""
from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date, timedelta

from lowass_sync.calendar.diagnose import diagnose
from lowass_sync.calendar.model import Event
from lowass_sync.calendar.outlook_name import DATE_TEXT, fold, parse_date
from lowass_sync.uia.tree import Node

PREVIOUS_PREFIXES = ("prejit na predchozi tyden", "go to previous week")  # folded: lower case, no diacritics
NEXT_PREFIXES = ("prejit na dalsi tyden", "go to next week")
TODAY_PREFIXES = ("prejit na dnesni den", "go to today")
RANGE_END = re.compile(rf"[\u2013\u2014-]\s*{DATE_TEXT}")  # a dash, then the end date 'D. month YYYY'
WEEK = timedelta(days=7)


def range_end(text: str) -> date | None:
    """End date of a range text ('07. – 13. prosinec 2026', '30. listopad – 06. prosinec 2026'); None when there is none."""
    found = list(RANGE_END.finditer(fold(text)))
    return parse_date(*found[-1].groups()) if found else None


def button_range(name: str) -> str:
    """The date range after the colon of a navigation button name (no event titles are in it); the whole name without a colon."""
    return name.split(":", 1)[-1].strip()


def nav_node(nodes: list[Node], prefixes: tuple[str, ...]) -> Node | None:
    return next((n for n in nodes if n.control_type == "Button" and fold(n.name).startswith(prefixes)), None)


def nav_button_names(nodes: list[Node]) -> tuple[str, str] | None:
    """(previous, next) button names, the key that changes when the calendar moves to another week."""
    previous, following = nav_node(nodes, PREVIOUS_PREFIXES), nav_node(nodes, NEXT_PREFIXES)
    return None if previous is None or following is None else (previous.name, following.name)


def visible_week(nodes: list[Node]) -> tuple[date, date] | None:
    """(first, last) day of the visible week from the two buttons; None when a button or its date is missing."""
    names = nav_button_names(nodes)
    if names is None:
        return None
    previous_end, next_end = range_end(names[0]), range_end(names[1])
    if previous_end is None or next_end is None:
        return None
    return previous_end + timedelta(days=1), next_end - WEEK


def snapshot_range(nodes: list[Node], events: list[Event]) -> tuple[date, date] | None:
    """Days a snapshot covers: the visible week, else the first and last day of its events, else None."""
    week = visible_week(nodes)
    if week is None and events:
        week = (min(e.start.date() for e in events), max(e.start.date() for e in events))
    return week


def union_window(ranges: Iterable[tuple[date, date]]) -> tuple[date, date]:
    """Smallest (first, last) day span that contains every range."""
    spans = list(ranges)
    return min(first for first, _ in spans), max(last for _, last in spans)


def sync_window(per_week: list[tuple[list[Node], list[Event]]]) -> tuple[date, date] | None:
    """Days the Google sync may delete: the union of the weeks read (None when no week has any known day)."""
    ranges = [r for nodes, events in per_week if (r := snapshot_range(nodes, events))]
    return union_window(ranges) if ranges else None


def diag_lines(snapshots: list[tuple[list[Node], bool]], weeks: int) -> list[str]:
    """diagnose() text of the visible week, or of every week under a '== week +k ==' header when weeks > 0."""
    if not weeks:
        return diagnose(snapshots[0][0])
    return [line for k, (nodes, _) in enumerate(snapshots) for line in (f"== week +{k} ==", *diagnose(nodes))]
