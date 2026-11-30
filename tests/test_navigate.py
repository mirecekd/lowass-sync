# tests/test_navigate.py
import argparse

import pytest

from lowass_sync.calendar.weeks import NEXT_PREFIXES, PREVIOUS_PREFIXES
from lowass_sync.uia import navigate
from lowass_sync.uia.navigate import find_button, press_week, read_weeks, weeks_session


class Fake:
    def __init__(self, control_type, name, kids=()):
        self.control_type, self.name, self.kids = control_type, name, list(kids)


def read(element):
    return {"control_type": element.control_type, "name": element.name}


def children(element):
    return element.kids


QUIET = {"sleep": lambda seconds: None, "foreground": lambda: "", "current": lambda root: "", "today": lambda root, target: True}


def window(next_name="Přejít na další týden: 07. \u2013 13. prosinec 2026"):
    return Fake("Window", "Fake", [
        Fake("Pane", "", [Fake("Button", "Přejít na předchozí týden: 23. \u2013 29. listopad 2026")]),
        Fake("Button", next_name),
        Fake("Button", "Other"),
    ])


def test_find_button_folded_prefix_depth_first():
    root = window()
    assert find_button(root, PREVIOUS_PREFIXES, children, read) is root.kids[0].kids[0]
    assert find_button(root, NEXT_PREFIXES, children, read) is root.kids[1]
    assert find_button(root, ("go to today",), children, read) is None


def test_find_button_ignores_non_buttons_and_english_prefix():
    root = Fake("Window", "", [Fake("Text", "Go to next week: x"), Fake("Button", "Go to next week: 07. \u2013 13. December 2026")])
    assert find_button(root, NEXT_PREFIXES, children, read) is root.kids[1]


class Clock:
    def __init__(self):
        self.now = 0.0

    def sleep(self, seconds):
        self.now += seconds

    def __call__(self):
        return self.now


def call_press(root, forward, invoke, wait_s=12.0):
    clock = Clock()
    return press_week(root, forward, wait_s, children=children, read=read, invoke=invoke, sleep=clock.sleep, clock=clock)


def test_press_week_true_after_name_change():
    root = window()
    pressed = []

    def invoke(button):
        pressed.append(button)
        root.kids[1].name = "Přejít na další týden: 14. \u2013 20. prosinec 2026"

    assert call_press(root, True, invoke) is True
    assert pressed == [root.kids[1]]


def test_press_week_false_on_timeout():
    assert call_press(window(), True, lambda button: None, wait_s=2.0) is False


def test_press_week_false_when_button_missing_or_invoke_fails():
    assert call_press(Fake("Window", "Fake"), True, lambda button: None) is False

    def broken(button):
        raise RuntimeError("fake COM error")

    assert call_press(window(), False, broken) is False


def test_weeks_session_goes_back_as_many_steps_as_succeeded():
    calls = []
    results = iter([True, True, False, False])  # the last forward step is repeated once

    def press(root, forward):
        calls.append(forward)
        return next(results) if forward else True

    with weeks_session("root", press, **QUIET) as walk:
        assert [walk.forward(), walk.forward(), walk.forward()] == [True, True, False]
    assert calls == [True, True, True, True, False, False]


def test_weeks_session_goes_back_after_an_exception():
    calls = []

    def press(root, forward):
        calls.append(forward)
        return True

    with pytest.raises(ValueError, match="fake failure"), weeks_session("root", press, **QUIET) as walk:
        walk.forward()
        raise ValueError("fake failure")
    assert calls == [True, False]


def test_read_weeks_stops_at_failed_step_keeps_weeks_and_returns(capsys):
    calls = []

    def press(root, forward):
        calls.append(forward)
        return not forward or calls.count(True) < 3

    shots = iter(range(10))
    weeks = read_weeks("root", argparse.Namespace(), 4, press, first=lambda r, a: ([], next(shots)), later=lambda r, a: ([], next(shots)),
                       **QUIET)
    assert [w[1] for w in weeks] == [0, 1, 2]
    assert calls == [True, True, True, True, False, False]
    assert "cannot move to week +3; keeping weeks +0..+2" in capsys.readouterr().out


def test_read_weeks_failed_step_prints_warning_with_week_index(capsys):
    read_weeks("root", argparse.Namespace(), 2, lambda root, forward: False, first=lambda r, a: ([], False), later=lambda r, a: ([], False),
               **QUIET)
    assert "cannot move to week +1" in capsys.readouterr().out


def test_module_imports_pywinauto_lazily():
    assert "pywinauto" not in vars(navigate)
