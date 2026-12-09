# tests/test_mail_view.py
import argparse

from lowass_sync.mail import pane, rows
from lowass_sync.mail.model import MailMessage, MailRow
from lowass_sync.uia.mail_view import (
    ensure_mail_view,
    find_row,
    list_rows,
    read_open_message,
    selected_row_id,
)


class Fake:
    def __init__(self, control_type, name, automation_id="", kids=()):
        self.control_type, self.name, self.automation_id, self.kids = control_type, name, automation_id, list(kids)


def read(element):
    return {"control_type": element.control_type, "name": element.name, "automation_id": element.automation_id}


def children(element):
    return element.kids


class Clock:
    now = 0.0

    def sleep(self, seconds):
        self.now += seconds

    def __call__(self):
        return self.now


def message_list(*items):
    return Fake("List", "Seznam zpráv", kids=items)


def row(row_id, name="Sbaleno Alice Test Subject 10:00 hello"):
    return Fake("ListItem", name, row_id, [Fake("CheckBox", "Vyberte konverzaci"), Fake("Group", "x", kids=[Fake("Text", "y")])])


def calendar_window():
    return Fake("Window", "Kalendář – Test User – Outlook", kids=[Fake("Button", "Pošta"), Fake("Button", "Kalendář")])


def run(root, invoke=lambda item: None, keys=lambda root: None):
    clock = Clock()
    return ensure_mail_view(root, children=children, read=read, invoke=invoke, keys=keys, sleep=clock.sleep, clock=clock)


def fake_parse_row(row_id, name):
    return MailRow(row_id, name)


def test_already_on_mail_presses_nothing():
    for title in ("Seznam zpráv", "Message list"):
        root = Fake("Window", "Doručená pošta", kids=[Fake("List", title)])
        assert run(root, invoke=lambda item: 1 / 0, keys=lambda root: 1 / 0) is True


def test_switches_through_the_app_bar_button_not_the_window_title():
    root = Fake("Window", "Pošta – Test User – Outlook", kids=[Fake("Button", "Kalendář"), Fake("Button", "Pošta")])
    pressed = []

    def invoke(item):
        pressed.append(item)
        root.kids.append(message_list())

    assert run(root, invoke=invoke) is True
    assert pressed == [root.kids[1]]


def test_falls_back_to_shortcut_when_invoke_fails_or_item_missing():
    for root, invoke in ((calendar_window(), lambda item: 1 / 0), (Fake("Window", "Calendar"), lambda item: None)):
        def keys(r, root=root):
            root.kids.append(message_list())

        assert run(root, invoke=invoke, keys=keys) is True


def test_false_when_the_mail_view_never_shows():
    assert run(calendar_window()) is False


def test_list_rows_takes_collapsed_rows_with_ids_at_any_depth(monkeypatch):
    monkeypatch.setattr(rows, "parse_row", fake_parse_row)
    nested = Fake("Group", "g", kids=[row("id-2", "Collapsed Bob Subject")])
    root = Fake("Window", "Pošta", kids=[
        Fake("List", "Jiný seznam", kids=[row("other")]),
        message_list(row("id-1"), nested, row("", "Sbaleno no id"), row("id-3", "Rozbaleno Carol Subject")),
    ])
    assert [r.row_id for r in list_rows(root, children, read)] == ["id-1", "id-2"]


def test_list_rows_empty_without_a_list(monkeypatch):
    monkeypatch.setattr(rows, "parse_row", lambda *a: 1 / 0)
    assert list_rows(Fake("Window", "Kalendář", kids=[row("id-1")]), children, read) == []


def test_find_row_returns_the_element_or_none():
    target = row("id-2")
    root = Fake("Window", "Pošta", kids=[message_list(row("id-1"), target)])
    assert find_row(root, "id-2", children, read) is target
    assert find_row(root, "gone", children, read) is None


def test_selected_row_id_uses_the_selection_flag_and_never_raises():
    first, second = row("id-1"), row("id-2")
    root = Fake("Window", "Pošta", kids=[message_list(first, second)])
    assert selected_row_id(root, children=children, read=read, is_selected=lambda e: e is second) == "id-2"
    assert selected_row_id(root, children=children, read=read, is_selected=lambda e: False) is None
    assert selected_row_id(root, children=children, read=read, is_selected=lambda e: 1 / 0) is None


def test_read_open_message_walks_the_window_and_parses_the_pane(monkeypatch):
    args = argparse.Namespace(depth=40, max_elements=100)
    seen = {}
    message = MailMessage("s", "a", "b", None, "body")

    def take(root, a):
        seen["take"] = (root, a)
        return ["node"], False

    def parse(nodes, row_id=""):
        seen["parse"] = (nodes, row_id)
        return message

    monkeypatch.setattr(pane, "parse_pane", parse)
    assert read_open_message("root", args, "id-1", take=take) is message
    assert seen == {"take": ("root", args), "parse": (["node"], "id-1")}
