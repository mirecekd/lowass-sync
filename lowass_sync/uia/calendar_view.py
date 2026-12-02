# lowass_sync/uia/calendar_view.py
"""Makes sure Outlook shows the calendar before it is read (a scheduled run may find the mail view). pywinauto is imported
lazily, so the logic is tested with fake elements."""
from __future__ import annotations

import time
from collections.abc import Callable

from lowass_sync.calendar.outlook_name import fold
from lowass_sync.calendar.weeks import TODAY_PREFIXES
from lowass_sync.uia.navigate import MAX_ELEMENTS, POLL_S, SETTLE_S, WAIT_S, find_button
from lowass_sync.uia.pywinauto_reader import children_of, read_element

RAIL_NAMES = ("kalendar", "calendar")  # folded name of the calendar item in the left app bar


def find_rail_item(root, children: Callable, read: Callable, max_elements: int = MAX_ELEMENTS):
    """First Button named exactly 'Kalendář'/'Calendar' (the app-bar toggle; its parent group, the window title and the
    'Moje kalendáře' list option share the name or look alike but are not Buttons)."""
    stack, seen = [root], 0
    while stack and seen < max_elements:
        element = stack.pop()
        seen += 1
        data = read(element)
        if data["control_type"] == "Button" and fold(data["name"]) in RAIL_NAMES:
            return element
        stack.extend(reversed(children(element)))
    return None


def open_item(info) -> None:
    from pywinauto.controls.uiawrapper import UIAWrapper  # type: ignore[import-not-found]  # Windows only

    wrapper = UIAWrapper(info)
    try:
        wrapper.invoke()
    except Exception:  # noqa: BLE001 - the app-bar item is a toggle button (it is off here, as the calendar is not shown)
        wrapper.toggle()


def send_ctrl_2(info) -> None:
    """Last resort: Outlook's shortcut for the calendar (takes the focus)."""
    from pywinauto.controls.uiawrapper import UIAWrapper  # type: ignore[import-not-found]  # Windows only

    UIAWrapper(info).type_keys("^2")


def ensure_calendar_view(root, *, children: Callable = children_of, read: Callable = read_element, invoke: Callable = open_item,
                         keys: Callable = send_ctrl_2, sleep: Callable = time.sleep, clock: Callable = time.monotonic) -> bool:
    """True when Outlook shows the calendar (the 'go to today' button exists), after switching to it if needed. Never raises."""
    try:
        if find_button(root, TODAY_PREFIXES, children, read) is not None:
            return True
        print("Outlook is not on the calendar: switching")
        item = find_rail_item(root, children, read)
        try:
            if item is None:
                raise LookupError("no calendar item in the app bar")
            invoke(item)
        except Exception:  # noqa: BLE001 - fall back to the shortcut
            keys(root)
        deadline = clock() + WAIT_S
        while clock() < deadline:
            sleep(POLL_S)
            if find_button(root, TODAY_PREFIXES, children, read) is not None:
                sleep(SETTLE_S)
                return True
    except Exception:  # noqa: BLE001 - a vanished element or a COM error means "could not switch"
        return False
    return False
