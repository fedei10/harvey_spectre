
import json

from unittest.mock import AsyncMock, Mock

import pytest

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    ToolMessage,
)

from app.ai_engineering.agent.graph import build_graph

from app.ai_engineering.agent.nodes import llm as llm_module

from app.ai_engineering.agent.tools.legal_search import (
    create_legal_search_tool,
)

from app.ai_engineering.legal_rag.retrieval import (
    BM25LegalRetriever,
)


@pytest.mark.asyncio
async def test_agent_executes_legal_search(monkeypatch):

    # Mock the retriever.

    retriever = Mock(spec=BM25LegalRetriever)

    retriever.search = AsyncMock(
        return_value=[]
    )

    legal_tool = create_legal_search_tool(
        retriever
    )

    tools = [
        legal_tool,
    ]

    # Simulate two LLM responses.

    fake_llm = Mock()

    fake_llm.ainvoke = AsyncMock(
        side_effect=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "search_legal_documents",
                        "args": {
                            "query": "contrat de travail",
                            "top_k": 5,
                        },
                        "id": "legal-call-1",
                        "type": "tool_call",
                    }
                ],
            ),
            AIMessage(
                content=(
                    "Insufficient legal evidence."
                ),
            ),
        ]
    )

    fake_get_llm = Mock(
        return_value=fake_llm
    )

    monkeypatch.setattr(
        llm_module,
        "get_llm",
        fake_get_llm,
    )

    # Compile the real graph without PostgreSQL.

    graph = build_graph(
        checkpointer=None,
        tools=tools,
    )

    result = await graph.ainvoke({
        "messages": [
            HumanMessage(
                content="Explain Tunisian labour law."
            )
        ]
    })

    # Verify that the legal retriever was executed.

    retriever.search.assert_awaited_once_with(
        query="contrat de travail",
        top_k=5,
    )

    # Verify the tool response.

    tool_messages = [
        message
        for message in result["messages"]
        if isinstance(message, ToolMessage)
    ]

    assert len(tool_messages) == 1

    tool_message = tool_messages[0]

    assert (
        tool_message.tool_call_id
        == "legal-call-1"
    )

    payload = json.loads(
        tool_message.content
    )

    assert payload["status"] == "no_matches"

    # Verify that the second LLM call received the evidence.

    second_call_messages = (
        fake_llm.ainvoke.await_args_list[1].args[0]
    )

    assert any(
        isinstance(message, ToolMessage)
        and message.tool_call_id == "legal-call-1"
        for message in second_call_messages
    )

    # Verify that the same registry reached the LLM node.

    for call in fake_get_llm.call_args_list:

        assert call.kwargs["tools"] is tools

    # Verify the final response.

    assert (
        result["messages"][-1].content
        == "Insufficient legal evidence."
    )

    assert fake_llm.ainvoke.await_count == 2
