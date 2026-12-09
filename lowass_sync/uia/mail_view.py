# lowass_sync/uia/mail_view.py
"""Reads the message list of the new Outlook and moves its selection (UI Automation). Makes sure the mail view is shown
first. pywinauto is imported lazily, so the logic is tested with fake elements."""
from __future__ import annotations

import argparse
import time
from collections.abc import Callable

from lowass_sync.calendar.outlook_name import fold
from lowass_sync.mail import pane, rows
from lowass_sync.mail.model import MailMessage, MailRow
from lowass_sync.uia.navigate import MAX_ELEMENTS, POLL_S, SETTLE_S, WAIT_S
from lowass_sync.uia.pywinauto_reader import children_of, read_element
from lowass_sync.uia.session import snapshot

LIST_NAMES = ("seznam zprav", "message list")  # folded name of the message list
RAIL_NAMES = ("posta", "mail")  # folded name of the mail item in the left app bar
ROW_PREFIXES = ("sbaleno", "collapsed")  # folded start of the name of a collapsed row


def find_message_list(root, children: Callable, read: Callable, max_elements: int = MAX_ELEMENTS):
    """First List (depth-first, tree order) named 'Seznam zpráv'/'Message list'; None when the mail view is not shown."""
    stack, seen = [root], 0
    while stack and seen < max_elements:
        element = stack.pop()
        seen += 1
        data = read(element)
        if data["control_type"] == "List" and fold(data["name"]) in LIST_NAMES:
            return element
        stack.extend(reversed(children(element)))
    return None


def find_rail_item(root, children: Callable, read: Callable, max_elements: int = MAX_ELEMENTS):
    """First Button named exactly 'Pošta'/'Mail' (the app-bar toggle; the window title is not a Button)."""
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
    except Exception:  # noqa: BLE001 - the app-bar item is a toggle button
        wrapper.toggle()


def send_ctrl_1(info) -> None:
    """Last resort: Outlook's shortcut for the mail view (takes the focus)."""
    from pywinauto.controls.uiawrapper import UIAWrapper  # type: ignore[import-not-found]  # Windows only

    UIAWrapper(info).type_keys("^1")


def ensure_mail_view(root, *, children: Callable = children_of, read: Callable = read_element, invoke: Callable = open_item,
                     keys: Callable = send_ctrl_1, sleep: Callable = time.sleep, clock: Callable = time.monotonic) -> bool:
    """True when Outlook shows the message list, after switching to the mail view if needed. Never raises."""
    try:
        if find_message_list(root, children, read) is not None:
            return True
        print("Outlook is not on the mail view: switching")
        item = find_rail_item(root, children, read)
        try:
            if item is None:
                raise LookupError("no mail item in the app bar")
            invoke(item)
        except Exception:  # noqa: BLE001 - fall back to the shortcut
            keys(root)
        deadline = clock() + WAIT_S
        while clock() < deadline:
            sleep(POLL_S)
            if find_message_list(root, children, read) is not None:
                sleep(SETTLE_S)
                return True
    except Exception:  # noqa: BLE001 - a vanished element or a COM error means "could not switch"
        return False
    return False


def row_elements(root, children: Callable = children_of, read: Callable = read_element,
                 max_elements: int = MAX_ELEMENTS) -> list[tuple[str, str, object]]:
    """(automation id, name, element) of every collapsed ListItem under the message list, in list order. Rows without an
    automation id are skipped. Empty when the list is missing."""
    message_list = find_message_list(root, children, read, max_elements)
    if message_list is None:
        return []
    found, stack, seen = [], list(reversed(children(message_list))), 0
    while stack and seen < max_elements:
        element = stack.pop()
        seen += 1
        data = read(element)
        if data["control_type"] != "ListItem":
            stack.extend(reversed(children(element)))
            continue
        if data["automation_id"] and fold(data["name"]).startswith(ROW_PREFIXES):
            found.append((data["automation_id"], data["name"], element))
    return found


def list_rows(root, children: Callable = children_of, read: Callable = read_element,
              max_elements: int = MAX_ELEMENTS) -> list[MailRow]:
    return [rows.parse_row(row_id, name) for row_id, name, _ in row_elements(root, children, read, max_elements)]


def find_row(root, row_id: str, children: Callable = children_of, read: Callable = read_element):
    """The element of the row with this automation id, or None (the list is virtualised: the row may have scrolled away)."""
    return next((element for found_id, _, element in row_elements(root, children, read) if found_id == row_id), None)


def read_open_message(root, args: argparse.Namespace, row_id: str = "", *, take: Callable = snapshot) -> MailMessage | None:
    """The message shown in the reading pane now (one walk of the whole window), None when none is open."""
    nodes, _ = take(root, args)
    return pane.parse_pane(nodes, row_id)


def select_row(info) -> None:
    from pywinauto.controls.uiawrapper import UIAWrapper  # type: ignore[import-not-found]  # Windows only

    wrapper = UIAWrapper(info)
    try:
        wrapper.select()
    except Exception:  # noqa: BLE001 - not every row exposes the SelectionItem pattern
        wrapper.invoke()


def row_is_selected(info) -> bool:
    from pywinauto.controls.uiawrapper import UIAWrapper  # type: ignore[import-not-found]  # Windows only

    return bool(UIAWrapper(info).iface_selection_item.CurrentIsSelected)


def selected_row_id(root, *, children: Callable = children_of, read: Callable = read_element,
                    is_selected: Callable = row_is_selected) -> str | None:
    """Automation id of the selected row, None when none is selected or on any failure (to restore the selection later)."""
    try:
        for row_id, _, element in row_elements(root, children, read):
            if is_selected(element):
                return row_id
    except Exception:  # noqa: BLE001 - a vanished element or a COM error means "unknown"
        return None
    return None
