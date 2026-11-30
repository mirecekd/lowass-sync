# lowass_sync/outlook_sync.py
"""Reads the calendar of the new Outlook (olk.exe) through UI Automation and writes the events of a day as an .ics file.

Usage (Windows): python -m lowass_sync.outlook_sync --out today.ics [--date YYYY-MM-DD] [--all]
Outlook must show the calendar (week or day view) of the wanted day.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date

from lowass_sync.calendar.diagnose import diagnose
from lowass_sync.calendar.ics import write_ics
from lowass_sync.calendar.outlook import filter_day, parse_events, today_from_nodes
from lowass_sync.uia.pywinauto_reader import announce_screen_reader
from lowass_sync.uia.session import settled_snapshot
from lowass_sync.uia_probe import choose


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, metavar="FILE", help="the .ics file to write")
    ap.add_argument("--date", type=date.fromisoformat, metavar="YYYY-MM-DD", help="day to export (default: today as Outlook shows it)")
    ap.add_argument("--all", action="store_true", help="export every visible day instead of one")
    ap.add_argument("--process", default="olk.exe", help="executable of the app")
    ap.add_argument("--window", default=None, metavar="REGEX")
    ap.add_argument("--tzid", default="Europe/Prague")
    ap.add_argument("--diag", action="store_true", help="print the masked structure of the tree (no titles) and exit")
    ap.add_argument("--list", action="store_true", help="also print the exported events (titles are private: not for sharing)")
    args = ap.parse_args(argv)
    # fields the shared window chooser and snapshot expect
    args.list_windows, args.pid = False, None
    args.depth, args.max_elements, args.enable_accessibility = 40, 20000, True
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    root = choose(args)
    announce_screen_reader(True)
    try:
        nodes, truncated = settled_snapshot(root, args)
    finally:
        announce_screen_reader(False)
    if truncated:
        print("warning: the tree was cut at the element cap; some events may be missing")
    if args.diag:
        print("\n".join(diagnose(nodes)))
        return 0
    events = parse_events(nodes)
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
