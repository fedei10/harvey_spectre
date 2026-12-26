
from langchain_core.tools import BaseTool

from langgraph.graph import END, StateGraph, START
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import StreamWriter

from app.ai_engineering.agent.state import AgentState

from app.ai_engineering.agent.nodes.llm import (
    call_model,
)

from app.ai_engineering.agent.nodes.plan import plan_research
from app.ai_engineering.agent.nodes.verify import verify_citations
from app.ai_engineering.agent.nodes.summarize import (
    summarize_conversation,
)


def build_graph(
    checkpointer,
    *,
    tools: list[BaseTool],
):

    builder = StateGraph(AgentState)

    async def llm_node(state: AgentState, writer: StreamWriter):

        return await call_model(
            state=state,
            tools=tools,
            writer=writer,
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

    builder.add_node("plan", plan_research)
    builder.add_node("verify", verify_citations)

    builder.add_conditional_edges(
        "summarize",
        lambda state: "plan" if state.get("mode") == "research" else "llm",
        ["plan", "llm"],
    )

    # The plan is a set of searches; without one the model takes over.
    builder.add_conditional_edges("plan", tools_condition, {"tools": "tools", END: "llm"})

    builder.add_conditional_edges(
        "llm",
        tools_condition,
        {"tools": "tools", END: "verify"},
    )

    builder.add_edge("verify", END)

    builder.add_edge(
        "tools",
        "llm",
    )

    return builder.compile(
        checkpointer=checkpointer,
    )
