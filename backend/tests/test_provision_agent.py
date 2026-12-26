from unittest.mock import AsyncMock, Mock

import pytest
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langgraph.errors import GraphRecursionError

from app.ai_engineering.agent.nodes import llm
from app.services.chat_errors import chat_error


def turn(model="chosen"):
    return [
        AIMessage(content="", response_metadata={"model_name": model}),
        ToolMessage(name="lookup_legal_reference", content="{}", artifact="unverified change", tool_call_id="t")
    ]


@pytest.mark.asyncio
async def test_auto_uses_reported_model_for_this_turn_only(monkeypatch):
    client = AsyncMock()
    get = Mock(return_value=client)
    monkeypatch.setattr(llm, "get_llm", get)
    state = {"messages": [*turn("previous"), HumanMessage(content="article 6-4"), *turn()], "model": "auto"}
    await llm.call_model(state, tools=[])
    assert get.call_args.kwargs["model"] == "chosen"
    assert client.ainvoke.await_args.args[0][0].content.count("unverified change") == 1
    state["model"] = "manual"
    await llm.call_model(state, tools=[])
    assert get.call_args.kwargs["model"] == "manual"


@pytest.mark.asyncio
async def test_repeat_research_is_bounded(monkeypatch):
    client = AsyncMock()
    get = Mock(return_value=client)
    monkeypatch.setattr(llm, "get_llm", get)
    messages = [HumanMessage(content="test"), *(turn()*6)]
    await llm.call_model({"messages":messages, "model":"auto"}, tools=[Mock()])
    assert get.call_args.kwargs["tools"] is None
    sent = client.ainvoke.await_args.args[0]
    assert not any(isinstance(m, ToolMessage) or getattr(m, "tool_calls", None) for m in sent)
    assert "Research results" in sent[-1].content and sent[1].content == "test"


def test_provider_errors_are_safe_and_identifiable():
    assert chat_error(TimeoutError("private"))[0] == 504
    assert "private" not in chat_error(TimeoutError("private"))[1]
    assert chat_error(GraphRecursionError("private"))[0] == 503


def test_no_tools_means_no_tools_field(monkeypatch):
    model = Mock()
    monkeypatch.setattr(llm, "ChatOpenAI", Mock(return_value=model))
    monkeypatch.setattr(llm, "settings", Mock())
    assert llm.get_llm("any", tools=None) is model
    model.bind_tools.assert_not_called()
    llm.get_llm("any", tools=[Mock()])
    model.bind_tools.assert_called_once()


@pytest.mark.asyncio
async def test_auto_tries_groq_then_freellmapi(monkeypatch):
    from langchain_core.runnables import RunnableLambda

    def rate_limited(_):
        raise RuntimeError("429")

    monkeypatch.setattr(llm.settings, "GROQ_CHAT_MODEL", "groq-model")
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "test-key")
    groq = Mock(return_value=RunnableLambda(rate_limited))
    monkeypatch.setattr(llm, "ChatGroq", groq)
    monkeypatch.setattr(llm, "ChatOpenAI", Mock(return_value=RunnableLambda(lambda _: AIMessage(content="backup"))))
    assert (await llm.get_llm("auto", tools=None, groq_first=True).ainvoke("x")).content == "backup"
    groq.reset_mock()
    llm.get_llm("chosen", tools=None)
    groq.assert_not_called()


@pytest.mark.asyncio
async def test_groq_model_name_is_never_sent_to_freellmapi(monkeypatch):
    monkeypatch.setattr(llm.settings, "GROQ_CHAT_MODEL", "groq-model")
    get = Mock(return_value=AsyncMock())
    monkeypatch.setattr(llm, "get_llm", get)
    await llm.call_model({"messages": [HumanMessage(content="q"), *turn("groq-model")], "model": "auto"}, tools=[])
    assert get.call_args.kwargs["model"] == "auto" and get.call_args.kwargs["groq_first"]


def test_each_conversation_has_its_own_gateway_session():
    from langchain_core.runnables import RunnableLambda
    session = RunnableLambda(lambda _: llm.gateway_session())
    a, again, b = (session.invoke(0, {"configurable": {"thread_id": t}}) for t in ("user-a", "user-a", "user-b"))
    assert a == again != b and "user-a" not in a
    assert llm.gateway_session() != llm.gateway_session()


@pytest.mark.asyncio
@pytest.mark.parametrize("requested", [None, "auto"])
async def test_a_failed_step_is_retried_on_another_model(monkeypatch, requested):
    """The default request (no model) must not retry the provider that just failed."""
    monkeypatch.setattr(llm.settings, "FREELLMAPI_MODEL_NAME", "auto")
    pinned, fallback = Mock(), Mock()
    pinned.ainvoke = AsyncMock(side_effect=RuntimeError("429"))
    fallback.ainvoke = AsyncMock(return_value=AIMessage(content="ok"))
    get = Mock(side_effect=lambda **kw: fallback if kw["model"] == "auto" else pinned)
    monkeypatch.setattr(llm, "get_llm", get)
    state = {"messages": [HumanMessage(content="q"), *turn("busy-model")], "model": requested}
    result = await llm.call_model(state, tools=[Mock()])
    assert result["messages"][0].content == "ok"
    assert pinned.ainvoke.await_count == 1
