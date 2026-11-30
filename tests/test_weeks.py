# tests/test_weeks.py
from datetime import date, datetime

import pytest

from lowass_sync.calendar.model import Event
from lowass_sync.calendar.weeks import (
    TODAY_PREFIXES,
    button_range,
    diag_lines,
    nav_button_names,
    range_end,
    snapshot_range,
    sync_window,
    union_window,
    visible_week,
)
from lowass_sync.uia.tree import Node

DASH = "\u2013"


def button(name, control_type="Button"):
    return Node(control_type, name, "", "", (0, 0, 0, 0), "p")


def nav(previous, following):
    return [button(f"Přejít na předchozí týden: {previous}"), button(f"Přejít na další týden: {following}")]


def test_range_end_same_month_cross_month_and_cross_year():
    assert range_end(f"07. {DASH} 13. prosinec 2026") == date(2026, 12, 13)
    assert range_end(f"30. listopad {DASH} 06. prosinec 2026") == date(2026, 12, 6)
    assert range_end(f"28. prosinec 2026 {DASH} 03. leden 2027") == date(2027, 1, 3)
    assert range_end("no range") is None
    assert range_end(f"01. {DASH} 31. foo 2026") is None


def test_visible_week_czech_same_month():
    nodes = nav(f"23. {DASH} 29. listopad 2026", f"07. {DASH} 13. prosinec 2026")
    assert visible_week(nodes) == (date(2026, 11, 30), date(2026, 12, 6))


def test_visible_week_cross_month_and_cross_year():
    nodes = nav(f"21. {DASH} 27. prosinec 2026", f"04. {DASH} 10. leden 2027")
    assert visible_week(nodes) == (date(2026, 12, 28), date(2027, 1, 3))


def test_visible_week_english():
    nodes = [button(f"Go to previous week: 23. {DASH} 29. November 2026"), button(f"Go to next week: 07. {DASH} 13. December 2026")]
    assert visible_week(nodes) == (date(2026, 11, 30), date(2026, 12, 6))


def test_visible_week_missing_button_or_wrong_type():
    assert visible_week(nav("x", "y")[:1]) is None
    assert visible_week([button(f"Přejít na další týden: 07. {DASH} 13. prosinec 2026")]) is None
    wrong = [button(n.name, "Text") for n in nav(f"23. {DASH} 29. listopad 2026", f"07. {DASH} 13. prosinec 2026")]
    assert visible_week(wrong) is None and nav_button_names(wrong) is None


def test_nav_button_names_returns_previous_and_next():
    nodes = nav(f"23. {DASH} 29. listopad 2026", f"07. {DASH} 13. prosinec 2026")
    assert nav_button_names(nodes) == (nodes[0].name, nodes[1].name)


def test_union_window_covers_every_range():
    ranges = [(date(2026, 11, 30), date(2026, 12, 6)), (date(2026, 12, 14), date(2026, 12, 20)), (date(2026, 12, 7), date(2026, 12, 13))]
    assert union_window(ranges) == (date(2026, 11, 30), date(2026, 12, 20))


def fake_event(day):
    return Event("Fake meeting", datetime(2026, 12, day, 9), datetime(2026, 12, day, 10))


def test_snapshot_range_falls_back_to_event_days():
    assert snapshot_range([], [fake_event(9), fake_event(3)]) == (date(2026, 12, 3), date(2026, 12, 9))
    assert snapshot_range([], []) is None


def test_sync_window_includes_an_empty_future_week():
    week0 = nav(f"23. {DASH} 29. listopad 2026", f"07. {DASH} 13. prosinec 2026")
    week1 = nav(f"30. listopad {DASH} 06. prosinec 2026", f"14. {DASH} 20. prosinec 2026")
    assert sync_window([(week0, [fake_event(2)]), (week1, [])]) == (date(2026, 11, 30), date(2026, 12, 13))
    assert sync_window([([], [])]) is None


def test_diag_lines_headers_only_with_weeks():
    snapshots = [([button("Fake")], False), ([button("Fake")], False)]
    assert not any(line.startswith("==") for line in diag_lines(snapshots, 0))
    lines = diag_lines(snapshots, 1)
    assert [line for line in lines if line.startswith("==")] == ["== week +0 ==", "== week +1 =="]


@pytest.mark.parametrize("weeks", [0, 1])
def test_diag_lines_without_nodes_does_not_fail(weeks):
    assert isinstance(diag_lines([([], False)], weeks), list)


def test_button_range_is_the_text_after_the_colon():
    assert button_range(f"Přejít na další týden: 07. {DASH} 13. prosinec 2026") == f"07. {DASH} 13. prosinec 2026"
    assert button_range("") == ""


def test_today_prefixes_are_folded_czech_and_english():
    assert TODAY_PREFIXES == ("prejit na dnesni den", "go to today")
