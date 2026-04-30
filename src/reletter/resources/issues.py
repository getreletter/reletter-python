"""Issue endpoints: list and look up."""

from __future__ import annotations

from typing import Any, AsyncIterator, Iterator

from .._base_client import AsyncBaseClient, BaseClient, quote_path
from ..pagination import aiter_pages, iter_pages


def _list_params(
    publication_id: str,
    per_page: int | None,
    page: int | None,
) -> dict[str, Any]:
    return dict(publication_id=publication_id, per_page=per_page, page=page)


class Issues:
    """List and look up newsletter issues."""

    def __init__(self, client: BaseClient) -> None:
        self._client = client

    def list(
        self,
        *,
        publication_id: str,
        per_page: int | None = None,
        page: int | None = None,
    ) -> dict[str, Any]:
        """Recent issues for a publication, in chronological order."""
        return self._client.get(
            "/api/issues/",
            params=_list_params(publication_id, per_page, page),
        )

    def iter_list(
        self,
        *,
        publication_id: str,
        per_page: int = 25,
        limit: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Iterate over every issue for a publication, auto-fetching pages."""

        def fetch(page: int, per_page: int) -> dict[str, Any]:
            return self.list(
                publication_id=publication_id, per_page=per_page, page=page
            )

        return iter_pages(fetch, items_key="issues", per_page=per_page, limit=limit)

    def get(self, issue_id: str) -> dict[str, Any]:
        """Full data for a single issue, including the body text and the
        publication it belongs to."""
        return self._client.get(f"/api/issues/{quote_path(issue_id)}/")


class AsyncIssues:
    """Async counterpart to :class:`Issues`."""

    def __init__(self, client: AsyncBaseClient) -> None:
        self._client = client

    async def list(
        self,
        *,
        publication_id: str,
        per_page: int | None = None,
        page: int | None = None,
    ) -> dict[str, Any]:
        return await self._client.get(
            "/api/issues/",
            params=_list_params(publication_id, per_page, page),
        )

    def iter_list(
        self,
        *,
        publication_id: str,
        per_page: int = 25,
        limit: int | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        async def fetch(page: int, per_page: int) -> dict[str, Any]:
            return await self.list(
                publication_id=publication_id, per_page=per_page, page=page
            )

        return aiter_pages(fetch, items_key="issues", per_page=per_page, limit=limit)

    async def get(self, issue_id: str) -> dict[str, Any]:
        return await self._client.get(f"/api/issues/{quote_path(issue_id)}/")
