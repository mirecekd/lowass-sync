# lowass_sync/gcal/auth.py
"""Google OAuth user credentials (installed-app flow) for a personal Gmail account; the token is cached outside the repo."""
from __future__ import annotations

import contextlib
import os
from pathlib import Path
from typing import Any

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
]
INSTALL_HINT = "pip install google-api-python-client google-auth google-auth-oauthlib"


def default_token_path() -> Path:
    return Path.home() / ".lowass-sync" / "gcal-token.json"


def _write_token(token_file: str, text: str) -> None:
    path = Path(token_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    with contextlib.suppress(OSError):  # permissions are not supported on every platform
        path.chmod(0o600)


def credentials_from_oauth(client_secret_file: str | None, token_file: str) -> Any:
    """Returns valid user credentials: cached token, refreshed token, or a new browser consent (written to token_file)."""
    try:
        from google.auth.exceptions import RefreshError
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise SystemExit(f"Google libraries are missing: {INSTALL_HINT}") from None
    credentials = Credentials.from_authorized_user_file(token_file, SCOPES) if Path(token_file).exists() else None
    if credentials and credentials.valid:
        return credentials
    if credentials and credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except RefreshError as exc:
            raise SystemExit(
                f"Google refused to refresh the token ({exc}). Re-run interactively to sign in again, and check that the "
                "OAuth consent screen is In production: tokens of apps in Testing expire after 7 days."
            ) from None
    else:
        if not client_secret_file:
            raise SystemExit(f"no usable token in {token_file}: give --gcal-oauth client_secret.json to sign in")
        flow = InstalledAppFlow.from_client_secrets_file(client_secret_file, SCOPES)
        credentials = flow.run_local_server(port=0)
    _write_token(token_file, credentials.to_json())
    return credentials
