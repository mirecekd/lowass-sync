# tests/test_calendar_view.py
from lowass_sync.alert import failure_streak, should_notify
from lowass_sync.uia.calendar_view import ensure_calendar_view, find_rail_item


class Fake:
    def __init__(self, control_type, name, kids=()):
        self.control_type, self.name, self.kids = control_type, name, list(kids)


def read(element):
    return {"control_type": element.control_type, "name": element.name}


def children(element):
    return element.kids


class Clock:
    now = 0.0

    def sleep(self, seconds):
        self.now += seconds

    def __call__(self):
        return self.now


def mail_window():
    return Fake("Window", "Doručená pošta – Dvořák Miroslav – Outlook", [Fake("Button", "Pošta"), Fake("Button", "Kalendář")])


def run(root, invoke=lambda item: None, keys=lambda root: None):
    clock = Clock()
    return ensure_calendar_view(root, children=children, read=read, invoke=invoke, keys=keys, sleep=clock.sleep, clock=clock)


def test_window_title_is_not_the_rail_item():
    root = mail_window()
    assert find_rail_item(root, children, read) is root.kids[1]
    assert find_rail_item(Fake("Window", "Kalendář – Dvořák Miroslav – Outlook"), children, read) is None


def test_already_on_calendar_presses_nothing():
    root = Fake("Window", "Kalendář", [Fake("Button", "Přejít na dnešní den")])
    assert run(root, invoke=lambda item: 1 / 0, keys=lambda root: 1 / 0) is True


def test_switches_through_the_app_bar():
    root = mail_window()
    run_log = []

    def invoke(item):
        run_log.append(item)
        root.kids.append(Fake("Button", "Přejít na dnešní den"))

    assert run(root, invoke=invoke) is True
    assert run_log == [root.kids[1]]


def test_falls_back_to_shortcut_when_invoke_fails_or_item_missing():
    for root, invoke in ((mail_window(), lambda item: 1 / 0), (Fake("Window", "Mail"), lambda item: None)):
        def keys(r, root=root):
            root.kids.append(Fake("Button", "Go to today"))

        assert run(root, invoke=invoke, keys=keys) is True


def test_false_when_the_calendar_never_shows():
    assert run(mail_window()) is False


def test_failure_streak_and_notify_rule():
    log = ["1 rc=0", "2 rc=1 old reason", "3 rc=1 no events", "4 rc=1 no events again"]
    assert failure_streak(log) == (3, "no events again")
    assert failure_streak(["1 rc=1 x", "2 rc=0"]) == (0, "")
    assert [n for n in range(10) if should_notify(n)] == [2, 4, 8]
