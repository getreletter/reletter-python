"""Smoke tests for the sync client. Uses respx to mock httpx."""

from __future__ import annotations

import httpx
import pytest
import respx

from reletter import (
    APIConnectionError,
    AuthenticationError,
    BadRequestError,
    RateLimitError,
    Reletter,
    ReletterError,
)
from reletter._base_client import DEFAULT_BASE_URL


def _make_client(**kwargs):
    return Reletter(api_key="test_key", max_retries=0, **kwargs)


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("RELETTER_API_KEY", raising=False)
    with pytest.raises(ValueError, match="No API key provided"):
        Reletter()


def test_env_key_picked_up(monkeypatch):
    monkeypatch.setenv("RELETTER_API_KEY", "env_key_123")
    client = Reletter()
    assert client._base_client._api_key == "env_key_123"
    client.close()


@respx.mock
def test_publications_get_sends_auth_header():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/publications/doomberg/").mock(
        return_value=httpx.Response(200, json={"publication": {"id": "doomberg"}})
    )
    with _make_client() as client:
        result = client.publications.get("doomberg")
    assert result == {"publication": {"id": "doomberg"}}
    assert route.called
    assert route.calls.last.request.headers["x-reletter-api-key"] == "test_key"


@respx.mock
def test_search_publications_passes_filters():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/search/publications/").mock(
        return_value=httpx.Response(200, json={"publications": [], "more": False})
    )
    with _make_client() as client:
        client.search.publications(
            query="ai",
            mode="topics",
            filters={"subscribers": {"gte": 5000}, "active": True},
            per_page=25,
        )
    assert route.called
    sent = route.calls.last.request.url.params
    assert sent["query"] == "ai"
    assert sent["mode"] == "topics"
    assert sent["per_page"] == "25"
    assert sent["filters"] == "subscribers:gte:5000,active:is:true"


@respx.mock
def test_iter_publications_auto_paginates():
    base = f"{DEFAULT_BASE_URL}/api/search/publications/"
    pages = [
        {"publications": [{"id": f"p{i}"} for i in range(50)], "more": True},
        {"publications": [{"id": "p50"}], "more": False},
    ]
    call_iter = iter(pages)
    respx.get(base).mock(
        side_effect=lambda req: httpx.Response(200, json=next(call_iter))
    )

    with _make_client() as client:
        ids = [p["id"] for p in client.search.iter_publications(per_page=50, query="x")]
    assert ids[0] == "p0"
    assert ids[-1] == "p50"
    assert len(ids) == 51


@respx.mock
def test_401_raises_authentication_error():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(401, json={"error": "API key is unknown or inactive."})
    )
    with _make_client() as client, pytest.raises(AuthenticationError) as excinfo:
        client.account.quota()
    assert excinfo.value.status_code == 401
    assert "API key" in excinfo.value.message


@respx.mock
def test_400_raises_bad_request():
    respx.get(f"{DEFAULT_BASE_URL}/api/publications/missing/").mock(
        return_value=httpx.Response(400, json={"error": "Not found."})
    )
    with _make_client() as client, pytest.raises(BadRequestError) as excinfo:
        client.publications.get("missing")
    assert excinfo.value.status_code == 400


@respx.mock
def test_429_raises_rate_limit():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(429, json={"error": "Slow down."})
    )
    with _make_client() as client, pytest.raises(RateLimitError):
        client.account.quota()


@respx.mock
def test_connection_error_wraps_httpx():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        side_effect=httpx.ConnectError("boom")
    )
    with _make_client() as client, pytest.raises(APIConnectionError):
        client.account.quota()


@respx.mock
def test_path_segments_are_url_encoded():
    """Ensure user-supplied IDs can't break out of the URL path."""
    route = respx.get(f"{DEFAULT_BASE_URL}/api/publications/foo%2Fbar/").mock(
        return_value=httpx.Response(200, json={"publication": {}})
    )
    with _make_client() as client:
        client.publications.get("foo/bar")
    assert route.called


@respx.mock
def test_charts_rankings():
    respx.get(
        f"{DEFAULT_BASE_URL}/api/charts/substack/finance-business/"
    ).mock(return_value=httpx.Response(200, json={"rankings": []}))
    with _make_client() as client:
        client.charts.rankings("substack", category="finance-business")


def test_error_base_class():
    err = ReletterError("oops", status_code=418, body={"error": "teapot"})
    assert err.message == "oops"
    assert err.status_code == 418
    assert err.body == {"error": "teapot"}
    assert "[418]" in str(err)
