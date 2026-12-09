# lowass_sync/mail_sync.py
"""Archives the mail of the new Outlook (olk.exe) read through UI Automation into a SQLite file.

Usage (Windows): python -m lowass_sync.mail_sync --db data/mail.db [--limit 20] [--read-bodies N] [--dry-run]
Phase 1 (default) only reads the message list and stores the rows. --read-bodies N (opt-in) also opens up to N rows that are
not stored yet in the reading pane and stores their text; the original selection is restored afterwards.
Only counts are printed (rows=<n> new=<n> [bodies=<n> stored=<n>]): subjects, senders and texts are private.
Exit codes: 0 ok, 1 nothing found (no rows: nothing is written), 2 usage.
"""
from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable
from pathlib import Path

from lowass_sync.mail import store as mail_store
from lowass_sync.mail.model import MailMessage
from lowass_sync.uia import mail_view
from lowass_sync.uia.pywinauto_reader import (
    announce_screen_reader,
    restored_if_minimized,
)
from lowass_sync.uia_probe import choose

PANE_WAIT_S = 8.0  # how long the reading pane may take to show the selected message
PANE_POLL_S = 0.5


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True, metavar="FILE", help="the SQLite archive (created when missing)")
    ap.add_argument("--limit", type=int, default=20, metavar="N", help="read at most N rows of the list (default: %(default)s)")
    ap.add_argument("--read-bodies", type=int, default=0, metavar="N", help="also open up to N rows not stored yet and store their text")
    ap.add_argument("--dry-run", action="store_true", help="read everything, write nothing to the archive")
    ap.add_argument("--restore-minimized", action="store_true",
                    help="show a minimised Outlook in the background for the read, then minimise it again")
    ap.add_argument("--process", default="olk.exe", help="executable of the app")
    ap.add_argument("--window", default=None, metavar="REGEX")
    ap.add_argument("--prefer-window", dest="window_prefer", default="Pošta|Mail|Doruč", metavar="REGEX",
                    help="of several matching windows use one with such a title first (default: %(default)s)")
    args = ap.parse_args(argv)
    if args.limit < 1:
        ap.error("--limit must be at least 1")
    if args.read_bodies < 0:
        ap.error("--read-bodies must not be negative")
    # fields the window chooser and snapshot expect
    args.list_windows, args.pid = False, None
    args.depth, args.max_elements, args.enable_accessibility = 40, 20000, True
    return args


def pane_key(msg: MailMessage | None) -> tuple | None:
    return None if msg is None else (msg.subject, msg.sender, msg.received, msg.body)


def read_body(root, args: argparse.Namespace, row_id: str, original_id: str | None, *, find: Callable = mail_view.find_row,
              select: Callable = mail_view.select_row, read: Callable = mail_view.read_open_message,
              sleep: Callable = time.sleep, clock: Callable = time.monotonic) -> MailMessage | None:
    """Selects the row and waits until the reading pane shows another message than before (with a subject).
    None when the row is not in the list or the pane does not change in time."""
    element = find(root, row_id)
    if element is None:
        return None
    stale = None if row_id == original_id else pane_key(read(root, args, row_id))  # the pane of the previous row
    select(element)
    deadline = clock() + PANE_WAIT_S
    while clock() < deadline:
        sleep(PANE_POLL_S)
        message = read(root, args, row_id)
        if message is not None and message.subject and (stale is None or pane_key(message) != stale):
            return message
    return None


def read_bodies(root, args: argparse.Namespace, store, row_ids: list[str], *, find: Callable = mail_view.find_row,
                select: Callable = mail_view.select_row, read: Callable = mail_view.read_open_message,
                selected: Callable = mail_view.selected_row_id, sleep: Callable = time.sleep,
                clock: Callable = time.monotonic) -> tuple[int, int]:
    """(rows tried, messages newly stored; nothing is stored when store is None). A failing row is counted, never fatal.
    The original selection is restored."""
    original, stored = selected(root), 0
    try:
        for row_id in row_ids:
            try:
                message = read_body(root, args, row_id, original, find=find, select=select, read=read, sleep=sleep, clock=clock)
                if message is not None and store is not None and store.add_message(message):
                    stored += 1
            except Exception as exc:  # noqa: BLE001 - one unreadable row must not stop the others
                print(f"a row could not be read: {type(exc).__name__}")  # type only: messages may hold private text
    finally:
        try:
            element = find(root, original) if original else None
            if element is not None:
                select(element)
        except Exception as exc:  # noqa: BLE001 - restoring the selection is a courtesy
            print(f"warning: the original selection was not restored: {type(exc).__name__}")
    return len(row_ids), stored


def open_store(args: argparse.Namespace):
    """The archive; a dry run never creates it (None when it does not exist yet)."""
    if args.dry_run and not Path(args.db).exists():
        return None
    return mail_store.Store(args.db)


def run(root, args: argparse.Namespace, *, list_rows: Callable = mail_view.list_rows, bodies: Callable = read_bodies) -> int:
    rows = list_rows(root)[: args.limit]
    if not rows:
        print("rows=0 new=0")
        print("no message rows found; nothing written. Is the mail view visible?")
        return 1
    store = open_store(args)
    try:
        known = store.known_row_ids() if store is not None else set()
        # a dry run cannot add the rows, so it estimates "new" from the known ids
        new = sum(r.row_id not in known for r in rows) if args.dry_run or store is None else mail_store.iter_rows(store, rows)
        print(f"rows={len(rows)} new={new}")
        if args.read_bodies:
            done = store.read_row_ids() if store is not None else set()
            wanted = [r.row_id for r in rows if r.row_id not in done][: args.read_bodies]
            tried, stored = bodies(root, args, None if args.dry_run else store, wanted)
            print(f"bodies={tried} stored={stored}")
    finally:
        if store is not None:
            store.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    root = choose(args)
    announce_screen_reader(True)
    try:
        with restored_if_minimized(int(getattr(root, "handle", 0) or 0), args.restore_minimized) as restored:
            if restored:
                print("the window was minimised: shown in the background for the read")
            if not mail_view.ensure_mail_view(root):
                print("warning: cannot switch Outlook to the mail view")
            return run(root, args)
    finally:
        announce_screen_reader(False)


if __name__ == "__main__":
    sys.exit(main())
