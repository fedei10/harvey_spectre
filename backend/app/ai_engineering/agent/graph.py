
from langchain_core.tools import BaseTool

from langgraph.graph import StateGraph, START
from langgraph.prebuilt import ToolNode, tools_condition

from app.ai_engineering.agent.state import AgentState

from app.ai_engineering.agent.nodes.llm import (
    call_model,
)

from app.ai_engineering.agent.nodes.summarize import (
    summarize_conversation,
)


def build_graph(
    checkpointer,
    *,
    tools: list[BaseTool],
):

    builder = StateGraph(AgentState)

    async def llm_node(state: AgentState):

        return await call_model(
            state=state,
            tools=tools,
        )

    builder.add_node(
        "summarize",
        summarize_conversation,
    )

    builder.add_node(
        "llm",
        llm_node,
    )

    builder.add_node(
        "tools",
        ToolNode(tools),
    )

    builder.add_edge(
        START,
        "summarize",
    )

    builder.add_edge(
        "summarize",
        "llm",
    )

    builder.add_conditional_edges(
        "llm",
        tools_condition,
    )

    builder.add_edge(
        "tools",
        "llm",
    )

    return builder.compile(
        checkpointer=checkpointer,
    )
