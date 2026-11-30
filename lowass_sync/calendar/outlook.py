# lowass_sync/calendar/outlook.py
"""Events of the new Outlook (olk.exe, WebView2) week view, read from a UI Automation tree snapshot (list of Node).

An event is a Button whose class contains 'content-', under a Group of class 'calendar-SelectionStyles-resizeBox',
inside the Group 'inDayScrollContainer'. The name of the Button is parsed by lowass_sync.calendar.outlook_name.
TODO: all-day items (no 'H:MM do H:MM' in the name) are skipped until their name format is seen.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

from lowass_sync.calendar.model import Event
from lowass_sync.calendar.outlook_name import DATE_TEXT, fold, parse_date, parse_name
from lowass_sync.uia.tree import Node

SCROLL_CONTAINER = "indayscrollcontainer"
RESIZE_BOX_CLASS = "calendar-selectionstyles-resizebox"
EVENT_CLASS_PART = "content-"
TODAY_TEXT = re.compile(rf"(?:dnesni datum|prejit na dnesni den): {DATE_TEXT}")


def is_event_button(node: Node, ancestors: list[Node]) -> bool:
    if node.control_type != "Button" or EVENT_CLASS_PART not in node.class_name:
        return False
    in_box = any(RESIZE_BOX_CLASS in a.class_name.lower() for a in ancestors)
    in_container = any(SCROLL_CONTAINER in f"{a.name} {a.automation_id} {a.class_name}".lower() for a in ancestors)
    return in_box and in_container


def parse_events(nodes: list[Node]) -> list[Event]:
    """Events in tree order; buttons outside the day grid and names that cannot be parsed are skipped."""
    events: list[Event] = []
    ancestors: list[Node] = []  # nodes come in depth-first order, so the ancestors are the last node of each lower depth
    for node in nodes:
        del ancestors[node.depth:]
        if is_event_button(node, ancestors):
            event = parse_name(node.name)
            if event is not None:
                events.append(event)
        ancestors.append(node)
    return events


def today_from_nodes(nodes: list[Node]) -> date | None:
    """Today as Outlook shows it: the DataGrid 'Dnešní datum: D. month YYYY' or the Button 'Přejít na dnešní den: ...'."""
    for node in nodes:
        if node.control_type not in ("DataGrid", "Button"):
            continue
        found = TODAY_TEXT.search(fold(node.name))
        if found:
            parsed = parse_date(*found.groups())
            if parsed is not None:
                return parsed
    return None


def filter_day(events: list[Event], day: date) -> list[Event]:
    """Events that take place on the day (an event running past midnight belongs to both days)."""
    begin = datetime.combine(day, time.min)
    return [e for e in events if begin <= e.start < begin + timedelta(days=1) or e.start < begin < e.end]
