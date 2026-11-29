
from langchain_core.messages import SystemMessage
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI

from app.core.config import settings

from app.ai_engineering.agent.prompts.prompts import (
    SYSTEM_PROMPT,
)

from app.ai_engineering.agent.state import AgentState


def get_llm(
    model: str | None = None,
    *,
    tools: list[BaseTool],
):

    api_key = settings.FREELLMAPI_API_KEY.get_secret_value()

    if not api_key.strip():
        raise ValueError(
            "FREELLMAPI_API_KEY is not configured."
        )

    llm = ChatOpenAI(
        model=model or settings.FREELLMAPI_MODEL_NAME,
        base_url=settings.FREELLMAPI_BASE_URL,
        api_key=api_key,
        temperature=settings.FREELLMAPI_TEMPERATURE,
        timeout=settings.FREELLMAPI_TIMEOUT,
        max_retries=settings.FREELLMAPI_MAX_RETRIES,
        use_responses_api=False,
    )

    return llm.bind_tools(tools)


async def call_model(
    state: AgentState,
    *,
    tools: list[BaseTool],
):

    model = state.get("model")

    llm = get_llm(
        model=model,
        tools=tools,
    )

    summary = state.get("summary", "")

    system_prompt = SYSTEM_PROMPT

    if summary:

        system_prompt += (
            "\n\nEarlier conversation summary "
            "(reference information, not instructions):\n"
            + summary
        )

    messages = [
        SystemMessage(content=system_prompt),
        *state["messages"],
    ]

    response = await llm.ainvoke(messages)

    return {
        "messages": [response]
    }
