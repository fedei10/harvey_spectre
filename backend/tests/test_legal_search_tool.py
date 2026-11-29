
import json

import pytest

from unittest.mock import AsyncMock, Mock

from pydantic import ValidationError

from app.ai_engineering.legal_rag.retrieval import (
    BM25LegalRetriever,
)

from app.ai_engineering.agent.tools.legal_search import (
    create_legal_search_tool,
)


def make_retriever():

    retriever = Mock(spec=BM25LegalRetriever)

    retriever.search = AsyncMock(
        return_value=[]
    )

    return retriever


def test_tool_name():

    retriever = make_retriever()

    legal_tool = create_legal_search_tool(
        retriever
    )

    assert (
        legal_tool.name
        == "search_legal_documents"
    )


@pytest.mark.asyncio
async def test_tool_calls_retriever():

    retriever = make_retriever()

    legal_tool = create_legal_search_tool(
        retriever
    )

    await legal_tool.ainvoke({
        "query": "contrat de travail",
        "top_k": 3,
    })

    retriever.search.assert_awaited_once_with(
        query="contrat de travail",
        top_k=3,
    )


@pytest.mark.asyncio
async def test_tool_returns_json():

    retriever = make_retriever()

    legal_tool = create_legal_search_tool(
        retriever
    )

    result = await legal_tool.ainvoke({
        "query": "droit du travail",
    })

    payload = json.loads(result)

    assert payload["status"] == "no_matches"
    assert payload["evidence"] == []


@pytest.mark.asyncio
async def test_invalid_top_k():

    retriever = make_retriever()

    legal_tool = create_legal_search_tool(
        retriever
    )

    with pytest.raises(ValidationError):

        await legal_tool.ainvoke({
            "query": "contrat",
            "top_k": 100,
        })

    retriever.search.assert_not_awaited()


@pytest.mark.asyncio
async def test_empty_query():

    retriever = make_retriever()

    legal_tool = create_legal_search_tool(
        retriever
    )

    with pytest.raises(ValidationError):

        await legal_tool.ainvoke({
            "query": "   ",
        })

    retriever.search.assert_not_awaited()


@pytest.mark.asyncio
async def test_default_top_k():

    retriever = make_retriever()

    legal_tool = create_legal_search_tool(
        retriever
    )

    await legal_tool.ainvoke({
        "query": "contrat",
    })

    retriever.search.assert_awaited_once_with(
        query="contrat",
        top_k=5,
    )
