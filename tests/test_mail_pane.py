# tests/test_mail_pane.py
from datetime import datetime

from lowass_sync.mail.pane import parse_pane, parse_received
from lowass_sync.uia.tree import Node


def node(control_type, name, depth, top=0, automation_id=""):
    return Node(control_type, name, automation_id, "", (0, top, 100, top + 10), f"{control_type}/{name}", depth)


def read_pane(nodes):
    msg = parse_pane(nodes)
    assert msg is not None
    return msg


def pane(body, group="Podokno pro čtení", doc="Text zprávy", extra=()):
    return [
        node("Window", "Outlook", 0),
        node("Text", "Unrelated list text", 1),
        node("Group", group, 2),
        node("Text", "Project kickoff", 3),
        *extra,
        node("Text", "Od: Novak Jan", 3),
        node("Button", "Od: Novak Jan", 4),
        node("Text", "Komu: Svoboda Petr", 3),
        node("Text", "Kopie: Dvorak A", 3),
        node("Text", "St 09.12.2026 15:16", 3),
        node("Text", "Odesílatel novak@example.test je mimo vaši organizaci.", 3),
        node("Document", doc, 3, automation_id="UniqueMessageBody_1"),
        *body,
        node("Text", "Footer outside the body", 3),
    ]


def test_full_message_czech():
    body = [node("Text", "Hi all,", 5, 100), node("Text", "please find", 5, 102), node("Text", "the plan.", 5, 140)]
    msg = parse_pane(pane(body, extra=[node("Text", "Externí", 3)]), "row-1")
    assert msg is not None
    assert msg.subject == "Project kickoff"
    assert msg.sender == "Novak Jan"
    assert msg.to == "Svoboda Petr"
    assert msg.received == datetime(2026, 12, 9, 15, 16)
    assert msg.external is True
    assert msg.row_id == "row-1"
    assert msg.body == "Hi all, please find\nthe plan."


def test_english_without_external_badge():
    msg = parse_pane(pane([node("Text", "Hello", 4, 5)], group="Reading pane", doc="Message body"))
    assert msg is not None
    assert msg.external is False
    assert msg.body == "Hello"


def test_english_headers():
    nodes = [
        node("Group", "Reading pane", 1),
        node("Text", "Subject line", 2),
        node("Text", "From: Doe Jane", 2),
        node("Text", "To: Roe Rick", 2),
        node("Text", "Wed 09.12.2026 08:05", 2),
        node("Document", "Message body", 2),
        node("Text", "Body", 3),
    ]
    msg = read_pane(nodes)
    assert (msg.sender, msg.to, msg.received) == ("Doe Jane", "Roe Rick", datetime(2026, 12, 9, 8, 5))


def test_no_document_returns_none():
    assert parse_pane([node("Group", "Podokno pro čtení", 1), node("Text", "Subject", 2)]) is None
    assert parse_pane([]) is None


def test_body_drops_empty_and_consecutive_duplicates():
    body = [node("Text", "Hello", 4, 0), node("Text", "", 4, 0), node("Text", "Hello", 4, 0), node("Text", "world", 4, 12)]
    assert read_pane(pane(body)).body == "Hello world"


def test_body_stops_at_depth_of_document():
    msg = read_pane(pane([node("Text", "in body", 4)]))
    assert msg.body == "in body"


def test_unparseable_date_is_none():
    nodes = [
        node("Group", "Podokno pro čtení", 1),
        node("Text", "Subject", 2),
        node("Text", "St 31.02.2026 15:16", 2),
        node("Document", "Text zprávy", 2),
    ]
    msg = read_pane(nodes)
    assert msg.received is None
    assert msg.body == ""


def test_parse_received_variants():
    assert parse_received("St 09.12.2026 15:16") == datetime(2026, 12, 9, 15, 16)
    assert parse_received("no date") is None
