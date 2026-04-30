"""CLI tests. We intercept the client via _make_client so no network is hit."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from reletter import _cli as cli
from reletter._exceptions import (
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
)


class _FakeClient:
    def __init__(self):
        self._closed = False

        class _Search:
            def publications(self_inner, **kwargs):
                return {"publications": [], "echo": kwargs}

            def issues(self_inner, **kwargs):
                return {"issues": [], "echo": kwargs}

            def autocomplete(self_inner, **kwargs):
                return {"suggestions": [], "echo": kwargs}

        class _Publications:
            def get(self_inner, pid):
                return {"publication": {"id": pid}}

        class _Issues:
            def list(self_inner, **kwargs):
                return {"issues": [], "echo": kwargs}

            def get(self_inner, iid):
                return {"issue": {"id": iid}}

        class _Contacts:
            def get(self_inner, pid):
                return {"contacts": {"id": pid}}

        class _Charts:
            def index(self_inner):
                return {"charts": []}

            def rankings(self_inner, platform, **kwargs):
                return {"rankings": [], "platform": platform, "echo": kwargs}

        class _Common:
            def languages(self_inner):
                return {"languages": []}

            def stats(self_inner):
                return {"stats": {}}

        class _Account:
            def quota(self_inner):
                return {"usage": 1, "quota": 10000}

        self.search = _Search()
        self.publications = _Publications()
        self.issues = _Issues()
        self.contacts = _Contacts()
        self.charts = _Charts()
        self.common = _Common()
        self.account = _Account()

    def close(self):
        self._closed = True


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def patch_client(monkeypatch):
    fake = _FakeClient()
    monkeypatch.setattr(cli, "_make_client", lambda: fake)
    return fake


def test_account_quota_emits_json(runner, patch_client):
    result = runner.invoke(cli.app, ["account", "quota"])
    assert result.exit_code == 0
    body = json.loads(result.stdout)
    assert body == {"usage": 1, "quota": 10000}


def test_publications_get_emits_json(runner, patch_client):
    result = runner.invoke(cli.app, ["publications", "get", "doomberg"])
    assert result.exit_code == 0
    assert json.loads(result.stdout)["publication"]["id"] == "doomberg"


def test_search_publications_passes_filters(runner, patch_client):
    result = runner.invoke(
        cli.app,
        [
            "search",
            "publications",
            "--query",
            "ai",
            "--filters",
            '{"subscribers":{"gte":5000}}',
        ],
    )
    assert result.exit_code == 0
    body = json.loads(result.stdout)
    assert body["echo"]["query"] == "ai"
    assert body["echo"]["filters"] == {"subscribers": {"gte": 5000}}


def test_filters_invalid_json_returns_usage_error(runner, patch_client):
    result = runner.invoke(
        cli.app,
        ["search", "publications", "--filters", "{not json}"],
    )
    assert result.exit_code == cli.EXIT_USAGE
    assert "not valid JSON" in result.stderr


def test_filters_raw_dsl_string_passthrough(runner, patch_client):
    result = runner.invoke(
        cli.app,
        ["search", "publications", "--filters", "subscribers:gte:5000,active:is:true"],
    )
    assert result.exit_code == 0
    body = json.loads(result.stdout)
    assert body["echo"]["filters"] == "subscribers:gte:5000,active:is:true"


def test_authentication_error_exits_4(runner, monkeypatch):
    class _Failing(_FakeClient):
        def __init__(self):
            super().__init__()
            self._real_account = self.account

            class _A:
                def quota(self_inner):
                    raise AuthenticationError("nope", status_code=401)

            self.account = _A()

    monkeypatch.setattr(cli, "_make_client", lambda: _Failing())
    result = runner.invoke(cli.app, ["account", "quota"])
    assert result.exit_code == cli.EXIT_AUTH
    err = json.loads(result.stderr)
    assert err["error"]["type"] == "AuthenticationError"


def test_missing_api_key_exits_4(runner, monkeypatch):
    monkeypatch.delenv("RELETTER_API_KEY", raising=False)

    def _make():
        from reletter import Reletter

        return Reletter()

    monkeypatch.setattr(cli, "_make_client", _make)
    result = runner.invoke(cli.app, ["account", "quota"])
    assert result.exit_code == cli.EXIT_AUTH


def test_rate_limit_exits_1(runner, monkeypatch):
    class _Failing(_FakeClient):
        def __init__(self):
            super().__init__()

            class _A:
                def quota(self_inner):
                    raise RateLimitError("slow", status_code=429)

            self.account = _A()

    monkeypatch.setattr(cli, "_make_client", lambda: _Failing())
    result = runner.invoke(cli.app, ["account", "quota"])
    assert result.exit_code == cli.EXIT_ERROR


def test_internal_server_error_exits_5(runner, monkeypatch):
    class _Failing(_FakeClient):
        def __init__(self):
            super().__init__()

            class _A:
                def quota(self_inner):
                    raise InternalServerError("boom", status_code=503)

            self.account = _A()

    monkeypatch.setattr(cli, "_make_client", lambda: _Failing())
    result = runner.invoke(cli.app, ["account", "quota"])
    assert result.exit_code == cli.EXIT_SERVER


def test_bad_request_exits_1_and_includes_body(runner, monkeypatch):
    class _Failing(_FakeClient):
        def __init__(self):
            super().__init__()

            class _P:
                def get(self_inner, pid):
                    raise BadRequestError(
                        "Not found.", status_code=400, body={"error": "Not found."}
                    )

            self.publications = _P()

    monkeypatch.setattr(cli, "_make_client", lambda: _Failing())
    result = runner.invoke(cli.app, ["publications", "get", "missing"])
    assert result.exit_code == cli.EXIT_ERROR
    err = json.loads(result.stderr)
    assert err["error"]["body"] == {"error": "Not found."}


def test_version_flag(runner):
    result = runner.invoke(cli.app, ["--version"])
    assert result.exit_code == 0
    from reletter import __version__

    assert __version__ in result.stdout


def test_help_lists_all_groups(runner):
    result = runner.invoke(cli.app, ["--help"])
    assert result.exit_code == 0
    for group in (
        "search",
        "publications",
        "issues",
        "contacts",
        "charts",
        "common",
        "account",
    ):
        assert group in result.stdout


def test_charts_rankings_with_variant(runner, patch_client):
    result = runner.invoke(
        cli.app,
        ["charts", "rankings", "substack", "--category", "top-50", "--variant", "free"],
    )
    assert result.exit_code == 0
    body = json.loads(result.stdout)
    assert body["platform"] == "substack"
    assert body["echo"]["variant"] == "free"


def test_client_is_closed_after_command(runner, monkeypatch):
    fake = _FakeClient()
    monkeypatch.setattr(cli, "_make_client", lambda: fake)
    runner.invoke(cli.app, ["account", "quota"])
    assert fake._closed
