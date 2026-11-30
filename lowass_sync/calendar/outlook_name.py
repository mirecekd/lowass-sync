# lowass_sync/calendar/outlook_name.py
"""Parsing of the accessible name of one Outlook calendar item (pure text, no UI Automation).

Name: TITLE, H:MM do H:MM, Weekday, D. month YYYY[, location][, Od: ORGANIZER], Busy|Free|Tentative[, recurrence suffix].
Titles, locations and organizers may contain commas, so the name is cut at the time/date anchor and the suffixes are
taken from the end. Matching is case- and diacritics-insensitive (Czech UI, ASCII-folded and English words are accepted).
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

from lowass_sync.calendar.model import Event

MONTHS = {
    "ledna": 1, "unora": 2, "brezna": 3, "dubna": 4, "kvetna": 5, "cervna": 6,
    "cervence": 7, "srpna": 8, "zari": 9, "rijna": 10, "listopadu": 11, "prosince": 12,
    # the UI also prints the nominative: "30. listopad 2026"
    "leden": 1, "unor": 2, "brezen": 3, "duben": 4, "kveten": 5, "cerven": 6,
    "cervenec": 7, "srpen": 8, "rijen": 10, "listopad": 11, "prosinec": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}
STATUSES = {
    "busy": "busy", "zaneprazdnen": "busy", "zaneprazdneny": "busy",
    "zaneprazdnen(y)": "busy", "free": "free", "volny": "free",
    "tentative": "tentative", "nezavazne": "tentative",
    "predbezne": "tentative",
}
RECURRENCE_SUFFIXES = {
    "opakovana udalost", "vyjimka opakovane zvlastni udalosti", "recurring event", "recurring event exception",
}
DECLINED_PREFIXES = ("odmitnuto: ", "declined: ")
MONTH_WORDS = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_TEXT = rf"(\d{{1,2}})\.? ({MONTH_WORDS}) (\d{{4}})"
ANCHOR = re.compile(rf", (\d{{1,2}}):(\d{{2}}) (?:do|to|-) (\d{{1,2}}):(\d{{2}}), [^,]+, {DATE_TEXT}(?=,|$)")
TEAMS_TEXT = "microsoft teams"
ORGANIZER_PREFIX = "od: "


def fold(text: str) -> str:
    """Lower case without diacritics; every character maps to exactly one, so indexes match the original text."""
    out = []
    for char in text:
        base = "".join(c for c in unicodedata.normalize("NFKD", char) if not unicodedata.combining(c)).lower()
        out.append(base if len(base) == 1 else char.lower())
    return "".join(out)


def parse_date(day: str, month: str, year: str) -> date | None:
    """Date from the parts of 'D. month YYYY' (month folded or English); None when it is not a real date."""
    try:
        return date(int(year), MONTHS[fold(month)], int(day))
    except (KeyError, ValueError):
        return None


def parse_name(name: str) -> Event | None:
    """The Event of a calendar item name, or None when the time/date anchor is missing or invalid."""
    text = " ".join(name.split())
    folded = fold(text)
    declined = False
    for prefix in DECLINED_PREFIXES:
        if folded.startswith(prefix):
            text, folded, declined = text[len(prefix):], folded[len(prefix):], True
            break
    anchors = list(ANCHOR.finditer(folded))
    if not anchors:
        return None
    anchor = anchors[-1]  # a title can imitate the anchor, the real one is the last
    day = parse_date(*anchor.group(5, 6, 7))
    if day is None:
        return None
    try:
        start = datetime.combine(day, datetime.min.time()).replace(hour=int(anchor.group(1)), minute=int(anchor.group(2)))
        end = start.replace(hour=int(anchor.group(3)), minute=int(anchor.group(4)))
    except ValueError:
        return None
    if end < start:
        end += timedelta(days=1)  # an item running past midnight
    segments = [s.strip() for s in text[anchor.end():].split(", ") if s.strip()]
    folded_segments = [fold(s) for s in segments]
    recurring = bool(folded_segments) and folded_segments[-1] in RECURRENCE_SUFFIXES
    if recurring:
        segments.pop()
        folded_segments.pop()
    status = "busy"
    if folded_segments and folded_segments[-1] in STATUSES:
        status = STATUSES[folded_segments[-1]]
        segments.pop()
        folded_segments.pop()
    organizer = ""
    for index, folded_segment in enumerate(folded_segments):
        if folded_segment.startswith(ORGANIZER_PREFIX):  # a name like "Surname, Name" spans several segments
            organizer = ", ".join(segments[index:])[len(ORGANIZER_PREFIX):].strip()
            segments = segments[:index]
            break
    teams = any(TEAMS_TEXT in fold(s) for s in segments)
    location = ", ".join(s for s in segments if TEAMS_TEXT not in fold(s))
    return Event(title=text[: anchor.start()].strip(), start=start, end=end, location=location, organizer=organizer,
                 status=status, declined=declined, teams=teams, recurring=recurring)
