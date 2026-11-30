# lowass_sync/gcal/run.py
"""Synchronises parsed Outlook events to a Google calendar (the glue between the parser, the planner and the API)."""
from __future__ import annotations

from datetime import date
from typing import Any

from lowass_sync.calendar.model import Event
from lowass_sync.gcal.client import GCalendar
from lowass_sync.gcal.plan import SyncPlan, SyncRefused, make_plan


def apply_plan(cal: GCalendar, plan: SyncPlan, dry_run: bool = False) -> str:
    counts = f"{len(plan.insert)} inserted, {len(plan.patch)} patched, {len(plan.delete)} deleted, {plan.unchanged} unchanged"
    if dry_run:
        return f"dry run: would have {counts}"
    for body in plan.insert:
        cal.insert(body)
    for event_id, body in plan.patch:
        cal.patch(event_id, body)
    for event_id in plan.delete:
        cal.delete(event_id)
    return counts


def make_calendar(args: Any, calendar_id: str) -> GCalendar:
    return GCalendar(calendar_id, key_file=args.gcal_key, oauth_client=args.gcal_oauth, token_file=args.gcal_token)


def list_google_calendars(args: Any) -> list[str]:
    """Lines "id<TAB>name" for every calendar the credentials can see."""
    return [f"{cal_id}\t{name}" for cal_id, name in make_calendar(args, "primary").list_calendars()]


def sync_to_google(events: list[Event], window: tuple[date, date], args: Any, cal: GCalendar | None = None) -> str:
    """events: the desired events (declined and excluded already dropped); window: the days that are managed."""
    cal = cal or make_calendar(args, args.gcal_calendar)
    remote = cal.list_managed(*window)
    try:
        plan = make_plan(events, remote, window, max_delete=args.max_delete, tzid=args.tzid)
    except SyncRefused as exc:
        raise SystemExit(str(exc)) from None
    return apply_plan(cal, plan, dry_run=args.dry_run)
