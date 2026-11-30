# tests/test_navigate_back.py
import argparse

from lowass_sync.uia.navigate import press_today, read_weeks
from tests.test_navigate import QUIET, Fake, children, read

ORIGINAL = "Go to next week: 07. \u2013 13. December 2026"


class FakeCalendar:
    """The 'next week' button name follows the week number; fail_back_at makes that back press fail."""

    def __init__(self, fail_back_at=None, today_works=True):
        self.week, self.fail_back_at, self.today_works = 0, fail_back_at, today_works
        self.backs, self.todays, self.forwards = 0, 0, 0

    def name(self, root):
        return f"Go to next week: week {self.week}" if self.week else ORIGINAL

    def press(self, root, forward):
        if forward:
            self.forwards += 1
            self.week += 1
        else:
            self.backs += 1
            if self.backs == self.fail_back_at:
                return False
            self.week -= 1
        return True

    def today(self, root, target):
        self.todays += 1
        self.week = 0 if self.today_works else self.week
        return self.today_works


def walk(calendar, count=2, **extra):
    options = {**QUIET, "current": calendar.name, "today": calendar.today, **extra}
    return read_weeks("root", argparse.Namespace(), count, calendar.press, first=lambda r, a: ([], False), later=lambda r, a: ([], False),
                      **options)


def test_way_back_ok_does_not_press_today(capsys):
    calendar = FakeCalendar()
    walk(calendar)
    assert (calendar.backs, calendar.todays) == (2, 0)
    assert "back on the original week" in capsys.readouterr().out


def test_failed_back_step_falls_back_to_today(capsys):
    calendar = FakeCalendar(fail_back_at=1)
    walk(calendar)
    out = capsys.readouterr().out
    assert calendar.todays == 1 and calendar.week == 0
    assert "warning: step back 1 of 2 failed" in out and out.rstrip().endswith("back on the original week")


def test_today_missing_warns_and_does_not_raise(capsys):
    calendar = FakeCalendar(fail_back_at=1, today_works=False)
    walk(calendar)
    out = capsys.readouterr().out
    assert "'go to today' button not found" in out
    assert "warning: Outlook is left on another week (original range: 07. \u2013 13. December 2026, now: week 2)" in out


def test_way_back_error_is_printed_not_raised(capsys):
    def broken(root, target):
        raise RuntimeError("fake COM error")

    walk(FakeCalendar(fail_back_at=1), today=broken)
    assert "the way back failed (RuntimeError)" in capsys.readouterr().out


def test_failed_forward_step_is_retried_once_after_a_pause():
    calls, pauses = [], []

    def press(root, forward):
        calls.append(forward)
        return len(calls) > 1  # the first press fails, the repeat works

    walks = read_weeks("root", argparse.Namespace(), 1, press, first=lambda r, a: ([], False), later=lambda r, a: ([], False),
                       **{**QUIET, "sleep": pauses.append})
    assert len(walks) == 2 and calls == [True, True, False] and pauses == [2.0]


def test_two_failed_presses_stop_the_walk(capsys):
    calls = []

    def press(root, forward):
        calls.append(forward)
        return False

    weeks = read_weeks("root", argparse.Namespace(), 3, press, first=lambda r, a: ([], False), later=lambda r, a: ([], False), **QUIET)
    assert len(weeks) == 1 and calls == [True, True]
    assert "cannot move to week +1" in capsys.readouterr().out


def test_focus_line_only_on_change(capsys):
    names = iter(["olk.exe", "olk.exe", "olk.exe", "mail.exe", "mail.exe"])
    walk(FakeCalendar(), count=2, foreground=lambda: next(names))
    assert capsys.readouterr().out.count("focus: ") == 2


def test_focus_line_shows_process_name_only(capsys):
    walk(FakeCalendar(), count=1, foreground=lambda: "olk.exe")
    assert "focus: olk.exe\n" in capsys.readouterr().out


def test_press_today_invokes_the_button_and_waits_for_the_target():
    root = Fake("Window", "", [Fake("Button", "Go to today"), Fake("Button", "Go to next week: week 1")])
    pressed = []

    def invoke(button):
        pressed.append(button.name)
        root.kids[1].name = ORIGINAL

    assert press_today(root, ORIGINAL, children=children, read=read, invoke=invoke, sleep=lambda s: None) is True
    assert pressed == ["Go to today"]


def test_press_today_false_without_button():
    assert press_today(Fake("Window", ""), "x", children=children, read=read, invoke=lambda b: None, sleep=lambda s: None) is False
