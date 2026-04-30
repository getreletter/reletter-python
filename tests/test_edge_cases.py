"""Misc edge cases: env vars, url encoding, headers, params, timeouts."""

from __future__ import annotations

import httpx
import pytest
import respx

from reletter import APIConnectionError, Reletter
from reletter._base_client import DEFAULT_BASE_URL, _clean_params, quote_path


def test_env_api_key_used_when_arg_missing(monkeypatch):
    monkeypatch.setenv("RELETTER_API_KEY", "from_env")
    client = Reletter()
    assert client._base_client._api_key == "from_env"
    client.close()


def test_explicit_arg_beats_env(monkeypatch):
    monkeypatch.setenv("RELETTER_API_KEY", "from_env")
    client = Reletter(api_key="explicit")
    assert client._base_client._api_key == "explicit"
    client.close()


def test_empty_string_api_key_rejected(monkeypatch):
    monkeypatch.delenv("RELETTER_API_KEY", raising=False)
    with pytest.raises(ValueError):
        Reletter(api_key="")


def test_quote_path_encodes_slashes():
    assert quote_path("foo/bar") == "foo%2Fbar"


def test_quote_path_encodes_dots_and_unicode():
    # Per quote_path's safe="" docstring.
    assert quote_path("../etc") == "..%2Fetc"
    assert quote_path("héllo") != "héllo"  # non-ASCII gets %-encoded


def test_clean_params_drops_none():
    assert _clean_params({"a": 1, "b": None, "c": "x"}) == {"a": "1", "c": "x"}


def test_clean_params_lowercases_bools():
    assert _clean_params({"highlight": True, "exclude": False}) == {
        "highlight": "true",
        "exclude": "false",
    }


@respx.mock
def test_user_agent_header_present():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(200, json={"usage": 0, "quota": 10000})
    )
    with Reletter(api_key="k", max_retries=0) as client:
        client.account.quota()
    ua = route.calls.last.request.headers.get("user-agent")
    assert ua and ua.startswith("reletter-python/")


@respx.mock
def test_search_threshold_passed_through():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/search/issues/").mock(
        return_value=httpx.Response(200, json={"issues": [], "more": False})
    )
    with Reletter(api_key="k", max_retries=0) as client:
        client.search.issues(query="ai", threshold=604800, highlight=True)
    params = route.calls.last.request.url.params
    assert params["threshold"] == "604800"
    assert params["highlight"] == "true"
    assert "filters" not in params  # encode_filters returns None for absent


@respx.mock
def test_unicode_query_is_percent_encoded():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/search/publications/").mock(
        return_value=httpx.Response(200, json={"publications": [], "more": False})
    )
    with Reletter(api_key="k", max_retries=0) as client:
        client.search.publications(query="café")
    raw_url = str(route.calls.last.request.url)
    # httpx percent-encodes; the byte sequence should not be raw café.
    assert "café" not in raw_url
    assert "caf" in raw_url  # part of the encoded form


@respx.mock
def test_filters_dict_with_in_operator():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/search/publications/").mock(
        return_value=httpx.Response(200, json={"publications": [], "more": False})
    )
    with Reletter(api_key="k", max_retries=0) as client:
        client.search.publications(
            filters={"language": {"any": ["en", "fr"]}, "active": True}
        )
    sent = route.calls.last.request.url.params["filters"]
    # any → hyphen-joined; clauses comma-joined
    assert "language:any:en-fr" in sent
    assert "active:is:true" in sent


@respx.mock
def test_response_with_non_dict_json_raises():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(200, json=["not", "a", "dict"])
    )
    with Reletter(api_key="k", max_retries=0) as client:
        with pytest.raises(APIConnectionError, match="unexpected JSON shape"):
            client.account.quota()


@respx.mock
def test_response_with_invalid_json_raises():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(200, content=b"<html>oh no</html>")
    )
    with Reletter(api_key="k", max_retries=0) as client:
        with pytest.raises(APIConnectionError, match="non-JSON"):
            client.account.quota()


@respx.mock
def test_error_response_with_no_body_uses_reason_phrase():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(503, content=b"")
    )
    with Reletter(api_key="k", max_retries=0) as client:
        with pytest.raises(Exception) as excinfo:
            client.account.quota()
    # Should not crash trying to extract a message; status code is preserved.
    assert excinfo.value.status_code == 503


@respx.mock
def test_baseurl_with_trailing_slash_is_normalized():
    # trailing / should be stripped so urls don't end up as //api/...
    route = respx.get("https://custom.example.com/api/accounts/quota/").mock(
        return_value=httpx.Response(200, json={"usage": 0, "quota": 100})
    )
    with Reletter(
        api_key="k", base_url="https://custom.example.com/", max_retries=0
    ) as client:
        client.account.quota()
    assert route.called


@respx.mock
def test_charts_rankings_with_variant():
    route = respx.get(
        f"{DEFAULT_BASE_URL}/api/charts/substack/finance-business/"
    ).mock(return_value=httpx.Response(200, json={"rankings": []}))
    with Reletter(api_key="k", max_retries=0) as client:
        client.charts.rankings("substack", category="finance-business", variant="paid")
    assert route.calls.last.request.url.params["variant"] == "paid"


@respx.mock
def test_close_after_use_does_not_double_close():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(200, json={"usage": 0, "quota": 100})
    )
    client = Reletter(api_key="k", max_retries=0)
    client.account.quota()
    client.close()
    client.close()  # idempotent
