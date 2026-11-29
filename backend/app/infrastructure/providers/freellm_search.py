from dataclasses import dataclass

import httpx


class WebSearchProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class WebSearchResult:
    title: str
    url: str
    content: str
    score: float | None = None


@dataclass(frozen=True)
class WebSearchResponse:
    query: str
    results: list[WebSearchResult]
    provider: str | None = None
    engine: str | None = None


class FreeLLMSearchClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._search_url = f"{base_url.rstrip('/')}/search"
        self._api_key = api_key
        self._timeout = timeout
        self._client = client

    async def search(
        self,
        *,
        query: str,
        max_results: int,
    ) -> WebSearchResponse:
        if self._client is not None:
            return await self._request(
                self._client,
                query=query,
                max_results=max_results,
            )

        async with httpx.AsyncClient(
            timeout=self._timeout,
        ) as client:
            return await self._request(
                client,
                query=query,
                max_results=max_results,
            )

    async def _request(
        self,
        client: httpx.AsyncClient,
        *,
        query: str,
        max_results: int,
    ) -> WebSearchResponse:
        try:
            response = await client.post(
                self._search_url,
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Bearer {self._api_key}",
                },
                json={
                    "query": query,
                    "max_results": max_results,
                },
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise WebSearchProviderError(
                "The FreeLLMAPI web search request failed."
            ) from error

        raw_results = payload.get("results", [])
        results = [
            WebSearchResult(
                title=str(item.get("title", "")),
                url=str(item.get("url", "")),
                content=str(
                    item.get("content", item.get("description", ""))
                ),
                score=(
                    float(item["score"])
                    if item.get("score") is not None
                    else None
                ),
            )
            for item in raw_results[:max_results]
            if isinstance(item, dict) and item.get("url")
        ]

        return WebSearchResponse(
            query=str(payload.get("query", query)),
            results=results,
            provider=(
                str(payload["provider"])
                if payload.get("provider") is not None
                else None
            ),
            engine=(
                str(payload["engine"])
                if payload.get("engine") is not None
                else None
            ),
        )
