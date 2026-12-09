# lowass_sync/mail/rows.py
"""Parses the name of one message-list row of the new Outlook (pure, no Windows imports).

Name: 'Sbaleno [Nepřečteno] [Obsahuje přílohy] [Externí odesílatel] [Zodpovězeno|Přeposláno] <senders> <subject> <time> <preview>'.
Sender and subject are not delimited, so both stay in MailRow.text; only the leading state words are stripped.
"""
from __future__ import annotations

import re

from lowass_sync.calendar.outlook_name import fold
from lowass_sync.mail.model import MailRow

# folded state phrase -> MailRow flag name ("" = recognised and dropped without a flag)
STATE_WORDS = {
    "sbaleno": "",
    "collapsed": "",
    "neprecteno": "unread",
    "neprectene": "unread",  # seen live: an unread row starts with "Nepřečtené", not with "Nepřečteno"
    "unread": "unread",
    "obsahuje prilohy": "attachments",
    "has attachments": "attachments",
    "externi odesilatel": "external",
    "external sender": "external",
    "zodpovezeno": "answered",
    "replied": "answered",
    "preposlano": "answered",
    "forwarded": "answered",
}
STATE_PHRASES = sorted(STATE_WORDS, key=len, reverse=True)
WHEN = re.compile(r"(?<![\w:.])(\d{1,2}:\d{2}|\d{1,2}\.\d{1,2}\.\d{4})(?![\w:]|\d)")


def parse_row(row_id: str, name: str) -> MailRow:
    """Flags from the leading state words, `when` from the first time/date token, `text` is the rest of the name."""
    text = " ".join(name.split())
    flags: set[str] = set()
    while True:
        folded = fold(text)
        phrase = next((p for p in STATE_PHRASES if folded == p or folded.startswith(p + " ")), None)
        if phrase is None:
            break
        if STATE_WORDS[phrase]:
            flags.add(STATE_WORDS[phrase])
        text = text[len(phrase):].lstrip()
    found = WHEN.search(text)
    return MailRow(
        row_id=row_id,
        text=text,
        when=found.group(1) if found else "",
        unread="unread" in flags,
        attachments="attachments" in flags,
        external="external" in flags,
        answered="answered" in flags,
    )
