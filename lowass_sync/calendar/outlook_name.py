# lowass_sync/calendar/outlook_name.py
"""Parsing of the accessible name of one Outlook calendar item (pure text, no UI Automation).

Name: TITLE, H:MM do H:MM, Weekday, D. month YYYY[, location][, Od: ORGANIZER], Busy|Free|Tentative[, recurrence suffix].
An all-day item has the words 'celodenní událost' (or 'all day event') instead of the time: TITLE, celodenní událost,
Weekday, D. month YYYY, ... (the rest as above; the tail is parsed by outlook_name_tail).
Titles, locations and organizers may contain commas, so the name is cut at the time/date anchor and the suffixes are
taken from the end. Matching is case- and diacritics-insensitive (Czech UI, ASCII-folded and English words are accepted).
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

from lowass_sync.calendar.model import Event
from lowass_sync.calendar.outlook_name_tail import parse_tail

MONTHS = {
    "ledna": 1, "unora": 2, "brezna": 3, "dubna": 4, "kvetna": 5, "cervna": 6,
    "cervence": 7, "srpna": 8, "zari": 9, "rijna": 10, "listopadu": 11, "prosince": 12,
    # the UI also prints the nominative: "30. listopad 2026"
    "leden": 1, "unor": 2, "brezen": 3, "duben": 4, "kveten": 5, "cerven": 6,
    "cervenec": 7, "srpen": 8, "rijen": 10, "listopad": 11, "prosinec": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}
DECLINED_PREFIXES = ("odmitnuto: ", "declined: ")
MONTH_WORDS = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_TEXT = rf"(\d{{1,2}})\.? ({MONTH_WORDS}) (\d{{4}})"
ANCHOR = re.compile(rf", (\d{{1,2}}):(\d{{2}}) (?:do|to|-) (\d{{1,2}}):(\d{{2}}), [^,]+, {DATE_TEXT}(?=,|$)")
# TODO: multi-day all-day format not seen yet; only the single-day form is matched, anything else stays unparsed.
ALL_DAY_ANCHOR = re.compile(rf", (?:celodenni udalost|all[ -]day event), [^,]+, {DATE_TEXT}(?=,|$)")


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
    timed = list(ANCHOR.finditer(folded))
    all_day = list(ALL_DAY_ANCHOR.finditer(folded))
    if not timed and not all_day:
        return None
    # a title can imitate an anchor, the real one is the last
    anchor = max(timed[-1:] + all_day[-1:], key=lambda m: m.start())
    is_all_day = anchor.re is ALL_DAY_ANCHOR
    day = parse_date(*anchor.group(*((1, 2, 3) if is_all_day else (5, 6, 7))))
    if day is None:
        return None
    start = datetime.combine(day, datetime.min.time())
    if is_all_day:
        end = start + timedelta(days=1)
    else:
        try:
            start = start.replace(hour=int(anchor.group(1)), minute=int(anchor.group(2)))
            end = start.replace(hour=int(anchor.group(3)), minute=int(anchor.group(4)))
        except ValueError:
            return None
        if end < start:
            end += timedelta(days=1)  # an item running past midnight
    segments = [s.strip() for s in text[anchor.end():].split(", ") if s.strip()]
    tail = parse_tail(segments, [fold(s) for s in segments])
    return Event(title=text[: anchor.start()].strip(), start=start, end=end, declined=declined, all_day=is_all_day, **tail)
