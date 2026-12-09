# lowass_sync/mail/mail_search.py
"""Command line search of the mail archive: python -m lowass_sync.mail.mail_search --db PATH QUERY [--limit N] [--json]."""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from lowass_sync.mail.store import Store


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lowass_sync.mail.mail_search", description="Search the mail archive (FTS5).")
    parser.add_argument("--db", required=True, help="path of the SQLite archive")
    parser.add_argument("query", help="words to find in subject, sender and body")
    parser.add_argument("--limit", type=int, default=10, help="maximum number of hits (default 10)")
    parser.add_argument("--json", action="store_true", help="print the hits as a JSON list")
    return parser


def format_hit(hit: dict) -> str:
    return f"{hit['uid']}  {hit['received']}  {hit['sender']}  {hit['subject']}\n    {hit['snippet']}"


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = Store(args.db)
    try:
        hits = store.search(args.query, args.limit)
    finally:
        store.close()
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
    else:
        for hit in hits:
            print(format_hit(hit))
    return 0 if hits else 1


if __name__ == "__main__":
    sys.exit(main())
