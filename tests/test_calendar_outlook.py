# tests/test_calendar_outlook.py
"""Outlook week-view parser: fake Nodes built by hand, fake titles/people only, no Windows."""
from datetime import date, datetime

from lowass_sync.calendar.outlook import filter_day, parse_events, today_from_nodes
from lowass_sync.calendar.outlook_name import parse_name
from lowass_sync.uia.tree import Node

BOX = "calendar-SelectionStyles-resizeBox"
EVENT_CLASS = "root-324 LqGse content-101 extra"


def make(control_type: str, name: str, depth: int, automation_id: str = "", class_name: str = "") -> Node:
    return Node(control_type, name, automation_id, class_name, (0, 0, 1, 1), f"{control_type}[{depth}]", depth, "enabled")


def grid(*names: str) -> list[Node]:
    """A window with the day grid: Group inDayScrollContainer > resizeBox Group > one event Button per name."""
    nodes = [make("Window", "Fake Calendar", 0), make("Group", "", 1, "inDayScrollContainer")]
    for name in names:
        nodes.append(make("Group", "", 2, class_name=BOX))
        nodes.append(make("Button", name, 3, class_name=EVENT_CLASS))
    return nodes


def only(name: str):
    events = parse_events(grid(name))
    assert len(events) == 1
    return events[0]


def test_plain_event():
    event = only("Fake standup, 9:00 do 9:30, pondělí, 4. května 2026, Busy")
    assert event.title == "Fake standup"
    assert event.start == datetime(2026, 5, 4, 9, 0)
    assert event.end == datetime(2026, 5, 4, 9, 30)
    assert (event.status, event.location, event.organizer) == ("busy", "", "")
    assert not (event.declined or event.teams or event.recurring)


def test_commas_in_title():
    event = only("Review, planning, and demo, 13:15 do 14:00, úterý, 5. května 2026, Busy")
    assert event.title == "Review, planning, and demo"
    assert event.start == datetime(2026, 5, 5, 13, 15)


def test_location_and_teams():
    place = only("Fake workshop, 10:00 do 11:00, středa, 6. května 2026, Room A, 2nd floor, Busy")
    assert place.location == "Room A, 2nd floor"
    assert not place.teams
    teams = only("Fake sync, 10:00 do 11:00, středa, 6. května 2026, Microsoft Teams Meeting, Busy")
    assert teams.teams
    assert teams.location == ""
    slovak = only("Fake sync, 10:00 do 11:00, středa, 6. května 2026, Microsoft Teams schôdza, Busy")
    assert slovak.teams


def test_organizer():
    event = only("Fake sync, 10:00 do 11:00, středa, 6. května 2026, Microsoft Teams, Od: Jan Fakeovy, Busy")
    assert event.organizer == "Jan Fakeovy"
    assert event.teams
    assert event.status == "busy"


def test_organizer_with_comma():
    event = only("Fake sync, 10:00 do 11:00, středa, 6. května 2026, Od: Fakeova, Eva, Free")
    assert event.organizer == "Fakeova, Eva"
    assert event.status == "free"


def test_declined():
    event = only("Odmítnuto: Fake retro, 15:00 do 16:00, čtvrtek, 7. května 2026, Free")
    assert event.declined
    assert event.title == "Fake retro"
    assert event.status == "free"


def test_tentative():
    assert only("Fake demo, 8:00 do 8:45, pátek, 8. května 2026, Nezávazně").status == "tentative"
    assert only("Fake demo, 8:00 do 8:45, pátek, 8. května 2026, Tentative").status == "tentative"


def test_czech_busy_and_free():
    assert only("Fake demo, 8:00 do 8:45, pátek, 8. května 2026, Zaneprázdněn").status == "busy"
    assert only("Fake demo, 8:00 do 8:45, pátek, 8. května 2026, Volný").status == "free"


def test_recurring():
    event = only("Fake daily, 9:00 do 9:15, pondělí, 4. května 2026, Busy, Opakovaná událost")
    assert event.recurring
    assert event.status == "busy"
    assert event.title == "Fake daily"


def test_recurring_exception():
    event = only("Fake daily, 9:00 do 9:15, pondělí, 4. května 2026, Od: Jan Fakeovy, Tentative, Výjimka opakované zvláštní události")
    assert event.recurring
    assert event.status == "tentative"
    assert event.organizer == "Jan Fakeovy"


def test_ascii_folded_input():
    event = only("ODMITNUTO: Fake daily, 9:00 do 9:15, pondeli, 4. kvetna 2026, Microsoft Teams, Od: Jan Fakeovy, "
                 "zaneprazdnen, Vyjimka opakovane zvlastni udalosti")
    assert event.declined
    assert event.teams
    assert event.recurring
    assert event.status == "busy"
    assert event.start == datetime(2026, 5, 4, 9, 0)


def test_all_months_and_english_month():
    assert only("Fake, 9:00 do 10:00, sobota, 3. září 2026, Busy").start.month == 9
    assert only("Fake, 9:00 do 10:00, sobota, 3. prosince 2026, Busy").start.month == 12
    assert only("Fake, 9:00 do 10:00, Saturday, 3. March 2026, Busy").start.month == 3


def test_end_before_start_rolls_to_next_day():
    event = only("Fake night, 23:00 do 0:30, pondělí, 4. května 2026, Busy")
    assert event.end == datetime(2026, 5, 5, 0, 30)


def test_unparsable_names_are_skipped():
    events = parse_events(grid("Fake all-day, pondělí, 4. května 2026, Free", "garbage", "",
                               "Fake, 9:00 do 10:00, pondělí, 31. února 2026, Busy",
                               "Fake ok, 9:00 do 10:00, pondělí, 4. května 2026, Busy"))
    assert [e.title for e in events] == ["Fake ok"]
    assert parse_name("Fake, 25:00 do 26:00, pondělí, 4. května 2026, Busy") is None


def test_non_event_buttons_are_ignored():
    name = "Fake standup, 9:00 do 9:30, pondělí, 4. května 2026, Busy"
    nodes = grid(name)
    nodes.append(make("Button", name, 3, class_name="root-1 plain"))  # no content- class
    nodes.append(make("Text", name, 3, class_name=EVENT_CLASS))  # not a Button
    nodes.append(make("Group", "", 1, "other"))
    nodes.append(make("Group", "", 2, class_name=BOX))
    nodes.append(make("Button", name, 3, class_name=EVENT_CLASS))  # outside inDayScrollContainer
    nodes.append(make("Button", name, 1, class_name=EVENT_CLASS))  # no resizeBox ancestor
    assert len(parse_events(nodes)) == 1


def test_event_after_sibling_subtree_keeps_correct_ancestors():
    nodes = grid("Fake one, 9:00 do 10:00, pondělí, 4. května 2026, Busy")
    nodes.append(make("Group", "", 1, "elsewhere"))
    nodes.append(make("Button", "Fake two, 9:00 do 10:00, pondělí, 4. května 2026, Busy", 2, class_name=EVENT_CLASS))
    assert [e.title for e in parse_events(nodes)] == ["Fake one"]


def test_today_from_datagrid():
    nodes = [make("Window", "w", 0), make("DataGrid", "Dnešní datum: 4. května 2026", 1)]
    assert today_from_nodes(nodes) == date(2026, 5, 4)


def test_today_from_button():
    nodes = [make("Window", "w", 0), make("Button", "Přejít na dnešní den: 12. prosince 2026", 1)]
    assert today_from_nodes(nodes) == date(2026, 12, 12)


def test_today_missing():
    assert today_from_nodes([make("Window", "w", 0), make("DataGrid", "Something else", 1)]) is None


def test_filter_day():
    events = parse_events(grid(
        "Fake a, 9:00 do 10:00, pondělí, 4. května 2026, Busy",
        "Fake b, 9:00 do 10:00, úterý, 5. května 2026, Busy",
        "Fake night, 23:00 do 1:00, úterý, 5. května 2026, Busy",
    ))
    assert [e.title for e in filter_day(events, date(2026, 5, 4))] == ["Fake a"]
    assert [e.title for e in filter_day(events, date(2026, 5, 5))] == ["Fake b", "Fake night"]
    assert [e.title for e in filter_day(events, date(2026, 5, 6))] == ["Fake night"]


def test_status_with_parentheses_is_not_organizer():
    from lowass_sync.calendar.outlook_name import parse_name
    event = parse_name("Porada, 9:00 do 9:30, úterý, 24. listopadu 2026, Od: Jan Fakeovy, Zaneprázdněn(ý)")
    assert event is not None
    assert event.organizer == "Jan Fakeovy" and event.status == "busy"


def test_nominative_month_and_container_in_class():
    from lowass_sync.calendar.outlook import filter_day, parse_events, today_from_nodes
    from lowass_sync.uia.tree import Node

    def n(ct, name="", cls="", depth=0):
        return Node(ct, name, "", cls, (0, 0, 1, 1), "p", depth, "enabled")

    nodes = [n("Group", cls="inDayScrollContainer sxatu customScrollBar"), n("Group", cls="O05RF calendar-SelectionStyles-resizeBoxParen", depth=1),
             n("Button", "Fake, 9:45 do 10:00, Pondělí, 30. listopad 2026, Schůzka Microsoft Teams, Od: Jan Fakeovy, Busy, Opakovaná událost",
               "root-246 LqGse content-249", depth=2),
             n("DataGrid", "listopad 2026, Vybrané datum 30. listopad 2026, Dnešní datum: 30. listopad 2026")]
    events = parse_events(nodes)
    assert len(events) == 1 and events[0].teams and events[0].recurring and events[0].organizer == "Jan Fakeovy"
    day = today_from_nodes(nodes)
    assert day is not None
    assert day.month == 11 and len(filter_day(events, day)) == 1
