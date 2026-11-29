import json

import httpx
import pytest
from pydantic import ValidationError

from app.ai_engineering.agent.tools.web_search import (
    WebSearchInput,
    create_web_search_tool,
)
from app.infrastructure.providers.freellm_search import (
    FreeLLMSearchClient,
)


@pytest.mark.asyncio
async def test_freellm_client_maps_search_results():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://freellm.test/v1/search"
        assert request.headers["Authorization"] == "Bearer test-key"
        assert json.loads(request.content) == {
            "query": "Tunisia news",
            "max_results": 2,
        }
        return httpx.Response(
            200,
            json={
                "query": "Tunisia news",
                "provider": "tavily",
                "engine": "tavily",
                "results": [
                    {
                        "title": "First",
                        "url": "https://example.com/first",
                        "content": "First result",
                        "score": 0.9,
                    },
                    {
                        "title": "Second",
                        "url": "https://example.com/second",
                        "content": "Second result",
                    },
                ],
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = FreeLLMSearchClient(
            base_url="http://freellm.test/v1",
            api_key="test-key",
            client=http_client,
        )
        response = await client.search(
            query="Tunisia news",
            max_results=2,
        )

    assert response.provider == "tavily"
    assert [result.title for result in response.results] == [
        "First",
        "Second",
    ]


@pytest.mark.asyncio
async def test_web_search_tool_returns_structured_results():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "query": "actualite Tunisie",
                "provider": "serper",
                "engine": "google",
                "results": [{
                    "title": "Actualite en Tunisie",
                    "url": "https://example.com/tunisie",
                    "content": "Dernieres informations",
                }],
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        tool = create_web_search_tool(
            FreeLLMSearchClient(
                base_url="http://freellm.test/v1/",
                api_key="test-key",
                client=http_client,
            )
        )
        payload = json.loads(await tool.ainvoke({
            "query": " actualite Tunisie ",
            "max_results": 3,
        }))

    assert tool.name == "web_search"
    assert payload["status"] == "ok"
    assert payload["query"] == "actualite Tunisie"
    assert payload["provider"] == "serper"
    assert payload["results"][0]["url"] == "https://example.com/tunisie"


@pytest.mark.asyncio
async def test_web_search_tool_handles_gateway_failure():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        tool = create_web_search_tool(
            FreeLLMSearchClient(
                base_url="http://freellm.test/v1",
                api_key="test-key",
                client=http_client,
            )
        )
        payload = json.loads(await tool.ainvoke({
            "query": "current Tunisian legislation",
        }))

    assert payload == {
        "status": "error",
        "reason": "web_search_provider_failed",
        "query": "current Tunisian legislation",
        "results": [],
    }


def test_web_search_schema_rejects_invalid_arguments():
    with pytest.raises(ValidationError):
        WebSearchInput(query="   ")

    with pytest.raises(ValidationError):
        WebSearchInput(query="valid", max_results=11)
