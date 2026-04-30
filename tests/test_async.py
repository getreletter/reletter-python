"""Async client smoke tests."""

from __future__ import annotations

import httpx
import pytest
import respx

from reletter import AsyncReletter, BadRequestError
from reletter._base_client import DEFAULT_BASE_URL


@pytest.mark.asyncio
@respx.mock
async def test_async_publications_get():
    respx.get(f"{DEFAULT_BASE_URL}/api/publications/doomberg/").mock(
        return_value=httpx.Response(200, json={"publication": {"id": "doomberg"}})
    )
    async with AsyncReletter(api_key="k", max_retries=0) as client:
        result = await client.publications.get("doomberg")
    assert result["publication"]["id"] == "doomberg"


@pytest.mark.asyncio
@respx.mock
async def test_async_iter_publications():
    base = f"{DEFAULT_BASE_URL}/api/search/publications/"
    pages = [
        {"publications": [{"id": f"p{i}"} for i in range(5)], "more": True},
        {"publications": [{"id": "p5"}], "more": False},
    ]
    it = iter(pages)
    respx.get(base).mock(
        side_effect=lambda req: httpx.Response(200, json=next(it))
    )
    async with AsyncReletter(api_key="k", max_retries=0) as client:
        ids = []
        async for p in client.search.iter_publications(per_page=5, query="x"):
            ids.append(p["id"])
    assert ids == [f"p{i}" for i in range(6)]


@pytest.mark.asyncio
@respx.mock
async def test_async_iter_respects_limit():
    base = f"{DEFAULT_BASE_URL}/api/search/publications/"
    respx.get(base).mock(
        return_value=httpx.Response(
            200,
            json={"publications": [{"id": f"p{i}"} for i in range(50)], "more": True},
        )
    )
    async with AsyncReletter(api_key="k", max_retries=0) as client:
        ids = []
        async for p in client.search.iter_publications(per_page=50, limit=7):
            ids.append(p["id"])
    assert len(ids) == 7
    assert ids[-1] == "p6"


@pytest.mark.asyncio
@respx.mock
async def test_async_propagates_errors():
    respx.get(f"{DEFAULT_BASE_URL}/api/publications/missing/").mock(
        return_value=httpx.Response(400, json={"error": "Not found."})
    )
    async with AsyncReletter(api_key="k", max_retries=0) as client:
        with pytest.raises(BadRequestError):
            await client.publications.get("missing")


@pytest.mark.asyncio
@respx.mock
async def test_async_close_closes_owned_client():
    """If we provide our own httpx.AsyncClient, we own it; otherwise the
    Reletter wrapper owns and closes it."""
    respx.get(f"{DEFAULT_BASE_URL}/api/accounts/quota/").mock(
        return_value=httpx.Response(200, json={"usage": 0, "quota": 10000})
    )
    client = AsyncReletter(api_key="k", max_retries=0)
    await client.account.quota()
    await client.aclose()
    # second close should be a no-op
    await client.aclose()
