# lowass_sync/calendar/outlook_name_tail.py
"""The part of a calendar item name after the date anchor: [location][, Od: ORGANIZER], Busy|Free|Tentative[, recurrence]."""
from __future__ import annotations

STATUSES = {
    "busy": "busy", "zaneprazdnen": "busy", "zaneprazdneny": "busy",
    "zaneprazdnen(y)": "busy", "free": "free", "volny": "free",
    "tentative": "tentative", "nezavazne": "tentative",
    "predbezne": "tentative",
}
RECURRENCE_SUFFIXES = {
    "opakovana udalost", "vyjimka opakovane zvlastni udalosti", "recurring event", "recurring event exception",
}
TEAMS_TEXT = "microsoft teams"
ORGANIZER_PREFIX = "od: "


def parse_tail(segments: list[str], folded_segments: list[str]) -> dict:
    """Event fields (location, organizer, status, teams, recurring) from the comma segments after the anchor.

    folded_segments are the segments passed through outlook_name.fold; both lists are consumed from the end.
    """
    segments, folded_segments = list(segments), list(folded_segments)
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
            folded_segments = folded_segments[:index]
            break
    is_teams = [TEAMS_TEXT in f for f in folded_segments]
    return {
        "location": ", ".join(s for s, t in zip(segments, is_teams, strict=True) if not t),
        "organizer": organizer,
        "status": status,
        "teams": any(is_teams),
        "recurring": recurring,
    }
