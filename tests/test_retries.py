"""Retry / backoff behaviour. We patch ``time.sleep`` and ``random.uniform``
so the tests stay fast and deterministic."""

from __future__ import annotations

import httpx
import pytest
import respx

from reletter import APIConnectionError, RateLimitError, Reletter
from reletter._base_client import DEFAULT_BASE_URL


@pytest.fixture(autouse=True)
def fast_backoff(monkeypatch):
    """Skip real sleeps in retry loops."""
    import reletter._base_client as bc

    monkeypatch.setattr(bc.time, "sleep", lambda *a, **k: None)
    # Async sleep too — irrelevant here but cheap.

    async def _no_sleep(*a, **k):
        return None

    monkeypatch.setattr(bc.asyncio, "sleep", _no_sleep)
    monkeypatch.setattr(bc.random, "uniform", lambda a, b: 0.0)


@respx.mock
def test_retries_429_then_succeeds():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        side_effect=[
            httpx.Response(429, json={"error": "slow"}),
            httpx.Response(200, json={"usage": 1, "quota": 10000}),
        ]
    )
    with Reletter(api_key="k", max_retries=2) as client:
        result = client.account.quota()
    assert result["usage"] == 1
    assert route.call_count == 2


@respx.mock
def test_retries_500_then_succeeds():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        side_effect=[
            httpx.Response(500, json={"error": "boom"}),
            httpx.Response(503, json={"error": "boom"}),
            httpx.Response(200, json={"usage": 0, "quota": 10000}),
        ]
    )
    with Reletter(api_key="k", max_retries=3) as client:
        result = client.account.quota()
    assert result["quota"] == 10000


@respx.mock
def test_giving_up_raises_rate_limit():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(429, json={"error": "slow"})
    )
    with Reletter(api_key="k", max_retries=2) as client:
        with pytest.raises(RateLimitError):
            client.account.quota()


@respx.mock
def test_max_retries_zero_does_not_retry():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(429, json={"error": "slow"})
    )
    with Reletter(api_key="k", max_retries=0) as client:
        with pytest.raises(RateLimitError):
            client.account.quota()
    assert route.call_count == 1


def test_negative_max_retries_rejected():
    with pytest.raises(ValueError, match="max_retries"):
        Reletter(api_key="k", max_retries=-1)


@respx.mock
def test_connect_error_retries():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        side_effect=[
            httpx.ConnectError("nope"),
            httpx.Response(200, json={"usage": 0, "quota": 10000}),
        ]
    )
    with Reletter(api_key="k", max_retries=2) as client:
        client.account.quota()
    assert route.call_count == 2


@respx.mock
def test_connect_error_max_retries_exceeded():
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        side_effect=httpx.ConnectError("nope")
    )
    with Reletter(api_key="k", max_retries=2) as client:
        with pytest.raises(APIConnectionError):
            client.account.quota()


@respx.mock
def test_400_does_not_retry():
    route = respx.get(f"{DEFAULT_BASE_URL}/api/publications/x/").mock(
        return_value=httpx.Response(400, json={"error": "bad"})
    )
    with Reletter(api_key="k", max_retries=3) as client:
        with pytest.raises(Exception):
            client.publications.get("x")
    assert route.call_count == 1


@respx.mock
def test_retry_after_header_is_honoured(monkeypatch):
    """Ensure the Retry-After header is parsed without crashing."""
    import reletter._base_client as bc

    captured = []
    monkeypatch.setattr(bc.time, "sleep", lambda s: captured.append(s))
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "2"}, json={"error": "slow"}),
            httpx.Response(200, json={"usage": 0, "quota": 10000}),
        ]
    )
    with Reletter(api_key="k", max_retries=2) as client:
        client.account.quota()
    assert captured and captured[0] == 2.0
