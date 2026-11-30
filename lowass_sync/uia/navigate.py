# lowass_sync/uia/navigate.py
"""Windows glue: moves the Outlook calendar by weeks with the 'next/previous week' buttons (UIA Invoke: no mouse, no focus
change) and reads several weeks. pywinauto is imported lazily, so the logic is tested with fake elements."""
from __future__ import annotations

import argparse
import contextlib
import time
from collections.abc import Callable, Iterator

from lowass_sync.calendar.outlook_name import fold
from lowass_sync.calendar.weeks import NEXT_PREFIXES, PREVIOUS_PREFIXES
from lowass_sync.uia.pywinauto_reader import children_of, read_element
from lowass_sync.uia.session import settled_snapshot, snapshot
from lowass_sync.uia.tree import Node

WAIT_S = 12.0  # how long a pressed button may take to change the calendar
POLL_S = 0.5
SETTLE_S = 1.0  # events load a moment after the new week range shows
MAX_ELEMENTS = 20000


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


class WeekWalk:
    """Counts the successful forward steps, so the way back is exactly as long."""

    def __init__(self, root, press: Callable[..., bool]) -> None:
        self.root, self.press, self.steps = root, press, 0

    def forward(self) -> bool:
        moved = self.press(self.root, True)
        self.steps += int(moved)
        return moved


@contextlib.contextmanager
def weeks_session(root, press: Callable[..., bool] = press_week) -> Iterator[WeekWalk]:
    """Yields a WeekWalk; on leaving (also on an exception) presses 'previous week' once per successful forward step."""
    walk = WeekWalk(root, press)
    try:
        yield walk
    finally:
        for back in range(walk.steps):
            if not press(root, False):
                print(f"warning: could not return to the original week (step back {back + 1} of {walk.steps} failed)")
                break


def read_weeks(root, args: argparse.Namespace, count: int, press: Callable[..., bool] = press_week,
               first: Callable = settled_snapshot, later: Callable = snapshot) -> list[tuple[list[Node], bool]]:
    """Snapshots of the visible week and of up to count following weeks, then back to the visible week. A failed step
    ends the walk with a warning and keeps the weeks read so far."""
    weeks = []
    with weeks_session(root, press) as walk:
        weeks.append(first(root, args))
        for k in range(1, count + 1):
            if not walk.forward():
                print(f"warning: cannot move to week +{k}; keeping weeks +0..+{k - 1}")
                break
            weeks.append(later(root, args))
    return weeks
