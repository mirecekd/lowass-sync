# tests/test_gcal_auth.py
import sys
import types
from pathlib import Path
from typing import ClassVar

import pytest

from lowass_sync.gcal import auth


class FakeRefreshError(Exception):
    pass


class FakeCredentials:
    """Stands for google.oauth2.credentials.Credentials; state is set per test."""
    loaded: "FakeCredentials | None" = None
    loaded_args: tuple = ()

    def __init__(self, valid=False, expired=False, refreshable=False, refresh_fails=False) -> None:
        self.valid, self.expired, self.refresh_fails = valid, expired, refresh_fails
        self.refresh_token = object() if refreshable else None
        self.refreshed = False

    @classmethod
    def from_authorized_user_file(cls, path, scopes):
        cls.loaded_args = (path, scopes)
        return cls.loaded

    def refresh(self, request):
        if self.refresh_fails:
            raise FakeRefreshError("invalid_grant")
        self.refreshed, self.valid = True, True

    def to_json(self):
        return '{"token": "fake-token"}'


class FakeFlow:
    created: ClassVar[list] = []

    @classmethod
    def from_client_secrets_file(cls, path, scopes):
        cls.created.append((path, scopes))
        return cls()

    def run_local_server(self, port):
        assert port == 0
        return FakeCredentials(valid=True)


@pytest.fixture
def fake_google(monkeypatch):
    FakeCredentials.loaded, FakeFlow.created = None, []
    modules = {
        "google.auth.exceptions": types.SimpleNamespace(RefreshError=FakeRefreshError),
        "google.auth.transport.requests": types.SimpleNamespace(Request=lambda: "fake-request"),
        "google.oauth2.credentials": types.SimpleNamespace(Credentials=FakeCredentials),
        "google_auth_oauthlib.flow": types.SimpleNamespace(InstalledAppFlow=FakeFlow),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)


@pytest.fixture
def token_file(tmp_path):
    path = tmp_path / "state" / "gcal-token.json"
    return path


def existing_token(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}", encoding="utf-8")


def test_default_token_path_is_outside_the_repo():
    assert auth.default_token_path() == Path.home() / ".lowass-sync" / "gcal-token.json"


def test_valid_cached_token_is_used_without_flow(fake_google, token_file):
    existing_token(token_file)
    cached = FakeCredentials(valid=True)
    FakeCredentials.loaded = cached
    assert auth.credentials_from_oauth("fake-client.json", str(token_file)) is cached
    assert FakeFlow.created == [] and FakeCredentials.loaded_args == (str(token_file), auth.SCOPES)


def test_expired_token_is_refreshed_and_saved(fake_google, token_file):
    existing_token(token_file)
    cached = FakeCredentials(expired=True, refreshable=True)
    FakeCredentials.loaded = cached
    assert auth.credentials_from_oauth("fake-client.json", str(token_file)) is cached
    assert cached.refreshed and FakeFlow.created == []
    assert token_file.read_text(encoding="utf-8") == '{"token": "fake-token"}'


def test_refresh_error_gives_clear_exit(fake_google, token_file):
    existing_token(token_file)
    FakeCredentials.loaded = FakeCredentials(expired=True, refreshable=True, refresh_fails=True)
    with pytest.raises(SystemExit, match="In production") as info:
        auth.credentials_from_oauth("fake-client.json", str(token_file))
    assert "Re-run interactively" in str(info.value) and FakeFlow.created == []


def test_flow_writes_token_file_with_private_mode(fake_google, token_file):
    credentials = auth.credentials_from_oauth("fake-client.json", str(token_file))
    assert credentials.valid
    assert FakeFlow.created == [("fake-client.json", auth.SCOPES)]
    assert token_file.read_text(encoding="utf-8") == '{"token": "fake-token"}'
    if sys.platform != "win32":
        assert token_file.stat().st_mode & 0o777 == 0o600


def test_token_without_refresh_token_runs_flow(fake_google, token_file):
    existing_token(token_file)
    FakeCredentials.loaded = FakeCredentials(expired=True, refreshable=False)
    auth.credentials_from_oauth("fake-client.json", str(token_file))
    assert len(FakeFlow.created) == 1


def test_missing_libraries_give_install_hint(monkeypatch, token_file):
    monkeypatch.setitem(sys.modules, "google_auth_oauthlib.flow", None)
    with pytest.raises(SystemExit, match="pip install google-api-python-client google-auth google-auth-oauthlib"):
        auth.credentials_from_oauth("fake-client.json", str(token_file))
