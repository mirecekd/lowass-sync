# tests/test_uia_choose.py
import argparse

from lowass_sync import uia_probe
from lowass_sync.uia.tree import WindowInfo

CALENDAR = WindowInfo(1, "Kalendář - Fake - Outlook", "OlkWebView", 10, "olk.exe")
COMPOSE = WindowInfo(2, "Fake subject - Message", "OlkWebView", 10, "olk.exe")
HIDDEN = WindowInfo(3, "", "Hidden", 10, "olk.exe")


def chosen_handle(monkeypatch, windows, **extra):
    monkeypatch.setattr(uia_probe, "top_windows", lambda: [(w, f"info{w.handle}") for w in windows])
    args = argparse.Namespace(list_windows=False, window=None, pid=None, process="olk.exe", **extra)
    return uia_probe.choose(args)


def test_preferred_title_wins_over_a_compose_window(monkeypatch):
    assert chosen_handle(monkeypatch, [COMPOSE, CALENDAR], window_prefer="Kalend|Calendar") == "info1"


def test_preference_is_case_insensitive_and_beats_the_untitled_rule(monkeypatch):
    assert chosen_handle(monkeypatch, [HIDDEN, COMPOSE, CALENDAR], window_prefer="kalendář") == "info1"


def test_without_a_preference_titled_windows_come_first_in_order(monkeypatch):
    assert chosen_handle(monkeypatch, [HIDDEN, COMPOSE, CALENDAR]) == "info2"
    assert chosen_handle(monkeypatch, [HIDDEN, COMPOSE, CALENDAR], window_prefer=None) == "info2"


def test_a_preference_matching_nothing_keeps_the_default_order(monkeypatch):
    assert chosen_handle(monkeypatch, [HIDDEN, COMPOSE, CALENDAR], window_prefer="nothing like this") == "info2"
