# lowass_sync/gcal/client.py
"""Thin Google Calendar client: lists, inserts, patches and deletes the events managed by this tool (private property lowass=1)."""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from typing import Any

from lowass_sync.gcal.auth import SCOPES, credentials_from_oauth, default_token_path

MANAGED_PROPERTY = "lowass=1"
MAX_ATTEMPTS = 3
RETRY_SLEEP_SECONDS = 1.0


def _status(exc: Exception) -> int | None:
    return getattr(getattr(exc, "resp", None), "status", None)


def _is_transient(exc: Exception) -> bool:
    status = _status(exc)
    return status is not None and (status == 429 or status >= 500)


def _build_service(key_file: str | None, oauth_client: str | None, token_file: str | None) -> Any:
    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
    except ImportError:
        raise SystemExit("Google libraries are missing: pip install google-api-python-client google-auth google-auth-oauthlib") from None
    if oauth_client or not key_file:  # no key file: the cached OAuth token alone
        credentials = credentials_from_oauth(oauth_client, token_file or str(default_token_path()))
    else:
        credentials = Credentials.from_service_account_file(key_file, scopes=SCOPES)
    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def _rfc3339(day: date) -> str:
    return datetime.combine(day, datetime.min.time()).astimezone().isoformat()


class GCalendar:
    def __init__(self, calendar_id: str, key_file: str | None = None, service: Any = None,
                 oauth_client: str | None = None, token_file: str | None = None) -> None:
        self.calendar_id = calendar_id
        self._service = service or _build_service(key_file, oauth_client, token_file)
        self._events = self._service.events()

    def list_calendars(self) -> list[tuple[str, str]]:
        """(id, summary) of every calendar in the account's calendar list."""
        found: list[tuple[str, str]] = []
        page_token = None
        while True:
            response = self._retry(self._service.calendarList().list(pageToken=page_token))
            found.extend((item["id"], item.get("summary", "")) for item in response.get("items", []))
            page_token = response.get("nextPageToken")
            if not page_token:
                return found

    def list_managed(self, day_from: date, day_to: date) -> list[dict]:
        """Managed events starting from the begin of day_from up to the end of day_to."""
        found: list[dict] = []
        page_token = None
        while True:
            response = self._retry(self._events.list(
                calendarId=self.calendar_id, privateExtendedProperty=MANAGED_PROPERTY,
                timeMin=_rfc3339(day_from), timeMax=_rfc3339(day_to + timedelta(days=1)),
                singleEvents=True, showDeleted=False, maxResults=250, pageToken=page_token,
            ))
            found.extend(response.get("items", []))
            page_token = response.get("nextPageToken")
            if not page_token:
                return found

    def insert(self, body: dict) -> None:
        self._retry(self._events.insert(calendarId=self.calendar_id, body=body))

    def patch(self, event_id: str, body: dict) -> None:
        self._retry(self._events.patch(calendarId=self.calendar_id, eventId=event_id, body=body))

    def delete(self, event_id: str) -> None:
        self._retry(self._events.delete(calendarId=self.calendar_id, eventId=event_id))

    @staticmethod
    def _retry(request: Any) -> Any:
        """Executes the request; retries on 429 and 5xx only, never on other client errors."""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                return request.execute()
            except Exception as exc:
                if attempt == MAX_ATTEMPTS or not _is_transient(exc):
                    raise
                time.sleep(RETRY_SLEEP_SECONDS)
        raise AssertionError("unreachable")
