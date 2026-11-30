# lowass_sync/uia/navigate.py
"""Windows glue: moves the Outlook calendar by weeks with the 'next/previous week' buttons (UIA Invoke: no mouse, no focus
change) and reads several weeks. pywinauto is imported lazily, so the logic is tested with fake elements."""
from __future__ import annotations

import argparse
import contextlib
import time
from collections.abc import Callable, Iterator

from lowass_sync.calendar.outlook_name import fold
from lowass_sync.calendar.weeks import (
    NEXT_PREFIXES,
    PREVIOUS_PREFIXES,
    TODAY_PREFIXES,
    button_range,
)
from lowass_sync.uia.pywinauto_reader import (
    children_of,
    foreground_process,
    read_element,
)
from lowass_sync.uia.session import settled_snapshot, snapshot
from lowass_sync.uia.tree import Node

WAIT_S = 12.0  # how long a pressed button may take to change the calendar
POLL_S = 0.5
SETTLE_S = 1.0  # events load a moment after the new week range shows
MAX_ELEMENTS = 20000
RETRY_WAIT_S = 2.0  # pause before the one repeat of a failed forward step


def find_button(root, prefixes: tuple[str, ...], children: Callable, read: Callable, max_elements: int = MAX_ELEMENTS):
    """First element (depth-first, tree order) that is a Button whose folded name starts with a prefix; None when none is."""
    stack, seen = [root], 0
    while stack and seen < max_elements:
        element = stack.pop()
        seen += 1
        data = read(element)
        if data["control_type"] == "Button" and fold(data["name"]).startswith(prefixes):
            return element
        stack.extend(reversed(children(element)))
    return None


def invoke_element(info) -> None:
    from pywinauto.controls.uiawrapper import UIAWrapper  # type: ignore[import-not-found]  # Windows only

    UIAWrapper(info).invoke()


def press_week(root, forward: bool, wait_s: float = WAIT_S, *, children: Callable = children_of, read: Callable = read_element,
               invoke: Callable = invoke_element, sleep: Callable = time.sleep, clock: Callable = time.monotonic) -> bool:
    """Presses 'next' (forward) or 'previous week' and waits until the name of the 'next week' button changes (a new range).
    False when the button is missing, the press fails or nothing changes within wait_s. Never raises."""
    try:
        button = find_button(root, NEXT_PREFIXES if forward else PREVIOUS_PREFIXES, children, read)
        watched = find_button(root, NEXT_PREFIXES, children, read)
        if button is None or watched is None:
            return False
        before = read(watched)["name"]
        invoke(button)
        deadline = clock() + wait_s
        while clock() < deadline:
            sleep(POLL_S)
            current = find_button(root, NEXT_PREFIXES, children, read)
            if current is not None and read(current)["name"] not in ("", before):
                sleep(SETTLE_S)
                return True
    except Exception:  # noqa: BLE001 - a vanished element or a COM error means "did not move"
        return False
    return False


def next_name(root, children: Callable = children_of, read: Callable = read_element) -> str:
    """Name of the 'next week' button (the range after the colon, no event titles); '' when unknown."""
    try:
        button = find_button(root, NEXT_PREFIXES, children, read)
        return "" if button is None else read(button)["name"]
    except Exception:  # noqa: BLE001
        return ""


def press_today(root, target: str, *, children: Callable = children_of, read: Callable = read_element,
                invoke: Callable = invoke_element, sleep: Callable = time.sleep, clock: Callable = time.monotonic) -> bool:
    """Presses 'go to today', waits until the 'next week' name is target. False when the button is missing or fails."""
    try:
        button = find_button(root, TODAY_PREFIXES, children, read)
        if button is None:
            return False
        invoke(button)
        deadline = clock() + WAIT_S
        while target and clock() < deadline and next_name(root, children, read) != target:
            sleep(POLL_S)
        sleep(SETTLE_S)
        return True
    except Exception:  # noqa: BLE001
        return False


class FocusWatch:
    """Prints 'focus: <process name>' when the foreground process changed since the previous check (never a title)."""

    def __init__(self, foreground: Callable[[], str]) -> None:
        self.foreground, self.last = foreground, None

    def check(self) -> None:
        try:
            name = self.foreground()
        except Exception:  # noqa: BLE001
            name = ""
        if name != self.last:
            self.last = name
            if name:
                print(f"focus: {name}")


class WeekWalk:
    """Counts the successful forward steps, so the way back is exactly as long. A failed step is repeated once."""

    def __init__(self, root, press: Callable[..., bool], sleep: Callable, focus: FocusWatch) -> None:
        self.root, self.press, self.sleep, self.focus, self.steps = root, press, sleep, focus, 0

    def forward(self) -> bool:
        moved = self.press(self.root, True) or (self.sleep(RETRY_WAIT_S), self.press(self.root, True))[1]
        self.steps += int(moved)
        self.focus.check()
        return moved


def go_back(walk: WeekWalk, original: str, today: Callable, current: Callable) -> None:
    """'Previous week' once per successful step; when a step fails or the 'next week' name differs from the original,
    'go to today'. Prints the outcome (ranges only)."""
    stepped_back = True
    for n in range(walk.steps):
        if not walk.press(walk.root, False):
            print(f"warning: step back {n + 1} of {walk.steps} failed")
            stepped_back = False
            break
    if not original:
        print("warning: the original week is unknown, the way back cannot be verified")
        return
    if not stepped_back or current(walk.root) != original:
        print("warning: not on the original week; pressing 'go to today'")
        if not today(walk.root, original):
            print("warning: 'go to today' button not found or failed")
    now = current(walk.root)
    if now == original:
        print("back on the original week")
    else:
        print(f"warning: Outlook is left on another week (original range: {button_range(original)}, now: {button_range(now)})")


@contextlib.contextmanager
def weeks_session(root, press: Callable[..., bool] = press_week, *, sleep: Callable = time.sleep,
                  foreground: Callable[[], str] = foreground_process, today: Callable = press_today,
                  current: Callable = next_name) -> Iterator[WeekWalk]:
    """Yields a WeekWalk; on leaving (also on an exception) goes back to the original week. Never raises from the way back."""
    focus = FocusWatch(foreground)
    walk, original = WeekWalk(root, press, sleep, focus), current(root)
    focus.check()
    try:
        yield walk
    finally:
        try:
            go_back(walk, original, today, current)
            focus.check()
        except Exception as exc:  # noqa: BLE001
            print(f"warning: the way back failed ({type(exc).__name__})")


def read_weeks(root, args: argparse.Namespace, count: int, press: Callable[..., bool] = press_week,
               first: Callable = settled_snapshot, later: Callable = snapshot, **session) -> list[tuple[list[Node], bool]]:
    """Snapshots of the visible week and of up to count following weeks, then back to the visible week. A failed step
    ends the walk with a warning and keeps the weeks read so far. session: weeks_session options (tests inject them)."""
    weeks = []
    with weeks_session(root, press, **session) as walk:
        weeks.append(first(root, args))
        for k in range(1, count + 1):
            if not walk.forward():
                print(f"warning: cannot move to week +{k}; keeping weeks +0..+{k - 1}")
                break
            weeks.append(later(root, args))
    return weeks
