# lowass_sync/outlook_sync.py
"""Reads the calendar of the new Outlook (olk.exe) through UI Automation and writes the events of a day as an .ics file.

Usage (Windows): python -m lowass_sync.outlook_sync --out today.ics [--date YYYY-MM-DD] [--all]
Outlook must show the calendar (week or day view) of the wanted day. --weeks N also reads the next N weeks (buttons).
Google: python -m lowass_sync.outlook_sync --gcal-calendar ID (--gcal-oauth client_secret.json | --gcal-key key.json) [--dry-run] [--exclude REGEX]
syncs every visible event to the Google calendar (events of this tool only; --max-delete N guards against mass deletes).
--gcal-oauth signs in as the owner of a personal Gmail account (token cached in --gcal-token); --gcal-key: service account.
python -m lowass_sync.outlook_sync --gcal-list (--gcal-oauth FILE | --gcal-key FILE) prints the calendar ids and names.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

from lowass_sync.calendar.ics import write_ics
from lowass_sync.calendar.model import Event
from lowass_sync.calendar.outlook import filter_day, parse_events, today_from_nodes
from lowass_sync.calendar.weeks import diag_lines, sync_window
from lowass_sync.gcal.auth import default_token_path
from lowass_sync.gcal.run import list_google_calendars, sync_to_google
from lowass_sync.uia.calendar_view import ensure_calendar_view
from lowass_sync.uia.navigate import read_weeks
from lowass_sync.uia.pywinauto_reader import (
    announce_screen_reader,
    restored_if_minimized,
)
from lowass_sync.uia_probe import choose

MAX_WEEKS = 8


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", metavar="FILE", help="the .ics file to write (needed without --gcal-calendar)")
    ap.add_argument("--gcal-calendar", metavar="ID", help="Google calendar id to sync to (needs --gcal-oauth or --gcal-key)")
    ap.add_argument("--gcal-key", metavar="FILE", help="service account key file of Google")
    ap.add_argument("--gcal-oauth", metavar="FILE", help="OAuth client secret JSON of Google (user sign-in)")
    ap.add_argument("--gcal-token", default=str(default_token_path()), metavar="FILE", help="Google: where the OAuth token is cached (default: %(default)s)")
    ap.add_argument("--gcal-list", action="store_true", help="Google: print the calendar ids and names and exit (needs --gcal-oauth or --gcal-key)")
    ap.add_argument("--exclude", type=lambda text: re.compile(text, re.IGNORECASE), metavar="REGEX",
                    help="drop events whose title matches (case-insensitive search); applies to .ics and Google")
    ap.add_argument("--dry-run", action="store_true", help="Google: show what would change, write nothing")
    ap.add_argument("--max-delete", type=int, default=10, metavar="N", help="Google: refuse to delete more than N events")
    ap.add_argument("--date", type=date.fromisoformat, metavar="YYYY-MM-DD", help="day to export (default: today in Outlook)")
    ap.add_argument("--all", action="store_true", help="export every visible day instead of one")
    ap.add_argument("--weeks", type=int, default=0, metavar="N", help="also read the next N weeks (0..8), then go back to this week")
    ap.add_argument("--process", default="olk.exe", help="executable of the app")
    ap.add_argument("--window", default=None, metavar="REGEX")
    ap.add_argument("--prefer-window", dest="window_prefer", default="Kalend|Calendar", metavar="REGEX",
                    help="of several matching windows use one with such a title first (default: %(default)s)")
    ap.add_argument("--tzid", default="Europe/Prague")
    ap.add_argument("--restore-minimized", action="store_true",
                    help="show a minimised Outlook in the background for the read, then minimise it again")
    ap.add_argument("--diag", action="store_true", help="print the masked structure of the tree (no titles) and exit")
    ap.add_argument("--list", action="store_true", help="also print the exported events (titles are private)")
    args = ap.parse_args(argv)
    if not 0 <= args.weeks <= MAX_WEEKS:
        ap.error(f"--weeks must be between 0 and {MAX_WEEKS}")
    if args.gcal_key and args.gcal_oauth:
        ap.error("--gcal-key and --gcal-oauth are alternatives: give only one")
    cached_token = not args.gcal_key and Path(args.gcal_token).exists()  # the token holds the client id, no client secret needed
    has_auth = bool(args.gcal_key or args.gcal_oauth or cached_token)
    if args.gcal_list:
        if not has_auth:
            ap.error("--gcal-list needs --gcal-oauth, --gcal-key or a cached token (--gcal-token)")
        return args
    if args.gcal_calendar and not has_auth:
        ap.error("--gcal-calendar needs --gcal-oauth or --gcal-key (no cached token found)")
    if (args.gcal_key or args.gcal_oauth) and not args.gcal_calendar:
        ap.error("--gcal-oauth and --gcal-key need --gcal-calendar")
    if not args.gcal_calendar and not args.out and not args.diag:
        ap.error("--out is required without --gcal-calendar")
    # fields the window chooser and snapshot expect
    args.list_windows, args.pid = False, None
    args.depth, args.max_elements, args.enable_accessibility = 40, 20000, True
    return args


def drop_excluded(events: list[Event], pattern: re.Pattern[str] | None) -> list[Event]:
    return events if pattern is None else [e for e in events if not pattern.search(e.title)]


def sync_google(events: list[Event], args: argparse.Namespace, window: tuple[date, date] | None = None) -> None:
    if not events:
        raise SystemExit("no events were parsed; refusing to sync (would delete everything). Is the calendar visible?")
    window = window or (min(e.start.date() for e in events), max(e.start.date() for e in events))
    wanted = [e for e in drop_excluded(events, args.exclude) if not e.declined]
    print(f"{len(wanted)} of {len(events)} event(s) wanted for {window[0]}..{window[1]}")
    print(sync_to_google(wanted, window, args))
    if args.list:
        for e in wanted:
            print(f"  {e.start:%Y-%m-%d %H:%M}-{e.end:%H:%M} {e.title}")


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    if args.gcal_list:
        print("\n".join(list_google_calendars(args)))
        return 0
    root = choose(args)
    announce_screen_reader(True)
    try:
        with restored_if_minimized(int(getattr(root, "handle", 0) or 0), args.restore_minimized) as restored:
            if restored:
                print("the window was minimised: shown in the background for the read")
            if not args.diag and not ensure_calendar_view(root):
                print("warning: cannot switch Outlook to the calendar")
            snapshots = read_weeks(root, args, args.weeks)
    finally:
        announce_screen_reader(False)
    nodes = snapshots[0][0]
    if any(truncated for _, truncated in snapshots):
        print("warning: the tree was cut at the element cap; some events may be missing")
    if args.diag:
        print("\n".join(diag_lines(snapshots, args.weeks)))
        return 0
    per_week = [(week_nodes, parse_events(week_nodes)) for week_nodes, _ in snapshots]
    events = [e for _, week_events in per_week for e in week_events]
    if args.gcal_calendar:
        sync_google(events, args, sync_window(per_week) if args.weeks else None)
        return 0
    events = drop_excluded(events, args.exclude)
    day = args.date or today_from_nodes(nodes)
    if not args.all:
        if day is None:
            raise SystemExit("cannot find today in the tree; give --date YYYY-MM-DD or --all")
        events = filter_day(events, day)
    write_ics(events, args.out, tzid=args.tzid)
    print(f"{len(events)} event(s) written to {args.out}" + ("" if args.all else f" for {day}"))
    if args.list:
        for e in events:
            print(f"  {e.start:%Y-%m-%d %H:%M}-{e.end:%H:%M} {e.title}" + (" [declined: not exported]" if e.declined else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
