# tests/test_mail_rows.py
from lowass_sync.mail.rows import parse_row


def test_all_flags_czech():
    row = parse_row(
        "id-1",
        "Sbaleno Nepřečteno Obsahuje přílohy Externí odesílatel Zodpovězeno Novak Jan; Svoboda Petr Project kickoff 15:48 Hi all, please find...",
    )
    assert row.row_id == "id-1"
    assert (row.unread, row.attachments, row.external, row.answered) == (True, True, True, True)
    assert row.when == "15:48"
    assert row.text == "Novak Jan; Svoboda Petr Project kickoff 15:48 Hi all, please find..."


def test_some_flags_and_forwarded():
    row = parse_row("id-2", "Sbaleno Externí odesílatel Přeposláno Dvorak A; Smith B Re: test scope 10:50 Hello, thank you...")
    assert (row.unread, row.attachments, row.external, row.answered) == (False, False, True, True)
    assert row.text.startswith("Dvorak A; Smith B Re: test scope")


def test_english_and_case_insensitive():
    row = parse_row("id-3", "Collapsed UNREAD has attachments External Sender Replied Doe Jane Weekly plan 09.12.2026 Notes...")
    assert (row.unread, row.attachments, row.external, row.answered) == (True, True, True, True)
    assert row.when == "09.12.2026"
    assert row.text == "Doe Jane Weekly plan 09.12.2026 Notes..."


def test_accent_insensitive():
    row = parse_row("id-4", "Sbaleno neprecteno obsahuje prilohy Novak Jan Report 08:05 text")
    assert row.unread and row.attachments


def test_no_time_token():
    row = parse_row("id-5", "Sbaleno Novak Jan Hello there")
    assert row.when == ""
    assert row.text == "Novak Jan Hello there"


def test_unknown_prefix_word_stays_in_text():
    row = parse_row("id-6", "Sbaleno Důležité Novak Jan Hello 12:00 x")
    assert row.text == "Důležité Novak Jan Hello 12:00 x"
    assert not row.unread


def test_state_word_inside_text_is_not_a_flag():
    row = parse_row("id-7", "Sbaleno Novak Jan Nepřečteno zprávy 12:00")
    assert not row.unread
    assert row.text == "Novak Jan Nepřečteno zprávy 12:00"


def test_time_is_standalone_token():
    row = parse_row("id-8", "Sbaleno Novak Jan Invoice 2026:12345 v1.2.2026 then 7:30 end")
    assert row.when == "7:30"


def test_empty_name():
    row = parse_row("id-9", "")
    assert row.text == "" and row.when == ""
    assert not (row.unread or row.attachments or row.external or row.answered)


def test_live_unread_form_without_collapsed_prefix():
    row = parse_row("id-6", "Nepřečtené Externí odesílatel Novak Jan Hello 18:32 Text")
    assert (row.unread, row.external) == (True, True)
    assert row.text == "Novak Jan Hello 18:32 Text"
    assert row.when == "18:32"
