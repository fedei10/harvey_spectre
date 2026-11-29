from functools import lru_cache

from langchain_core.messages import SystemMessage
from langchain_openai import ChatOpenAI

from app.config import settings
from app.ai_engineering.agent.prompts.prompts import SYSTEM_PROMPT
from app.schemas.agent import AgentState
from app.ai_engineering.agent.tools.OpenaiTools import tools


def get_llm(model=None):

    api_key = settings.FREELLMAPI_API_KEY.get_secret_value()

    if not api_key.strip():
        raise ValueError("FREELLMAPI_API_KEY is not configured.")

    llm = ChatOpenAI(
        model=model if model else settings.FREELLMAPI_MODEL_NAME,
        base_url=settings.FREELLMAPI_BASE_URL,
        api_key=api_key,
        temperature=settings.FREELLMAPI_TEMPERATURE,
        timeout=settings.FREELLMAPI_TIMEOUT,
        max_retries=settings.FREELLMAPI_MAX_RETRIES,
        use_responses_api=False,
    )

    return llm.bind_tools(tools)


async def call_model(state: AgentState):

    model = state.get("model")
    llm = get_llm(model=model)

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

    return {"messages": [response]}