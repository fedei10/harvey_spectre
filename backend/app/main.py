
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import system
from app.api.v1 import chatbot, health

from app.core.config import settings
from app.core.data_config import ElasticsearchSettings

from app.ai_engineering.agent.graph import build_graph

from app.ai_engineering.agent.tools.legal_search import (
    create_legal_search_tool,
)
from app.ai_engineering.agent.tools.web_search import (
    create_web_search_tool,
)

from app.ai_engineering.legal_rag.retrieval import (
    BM25LegalRetriever,
)

from app.infrastructure.postgres.checkpoint import (
    postgres_checkpointer,
)

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)
from app.infrastructure.providers.freellm_search import (
    FreeLLMSearchClient,
)


@asynccontextmanager
async def lifespan(app: FastAPI):

    elasticsearch_client = create_elasticsearch_client()

    try:

        app.state.elasticsearch = elasticsearch_client

        elasticsearch_settings = ElasticsearchSettings()

        # Initialize the legal retriever.

        retriever = BM25LegalRetriever(
            client=elasticsearch_client,
            index_name=(
                elasticsearch_settings.ELASTICSEARCH_INDEX
            ),
        )

        # Create the legal search tool.

        legal_search_tool = create_legal_search_tool(
            retriever=retriever,
        )

        web_search_client = FreeLLMSearchClient(
            base_url=settings.FREELLMAPI_BASE_URL,
            api_key=settings.FREELLMAPI_API_KEY.get_secret_value(),
            timeout=settings.WEB_SEARCH_TIMEOUT,
        )
        web_search_tool = create_web_search_tool(
            client=web_search_client,
        )

        # Centralized tool registry.

        tools = [
            legal_search_tool,
            web_search_tool,
        ]

        # Compile the agent graph.

        async with postgres_checkpointer(
            setup=True,
        ) as saver:

            app.state.graph = build_graph(
                checkpointer=saver,
                tools=tools,
            )

            yield

    finally:

        await elasticsearch_client.close()


app = FastAPI(
    lifespan=lifespan,
    title=settings.APP_NAME,
    description="LangGraph",
    version=settings.APP_VERSION,
)

app.include_router(
    chatbot.router,
    prefix="/v1",
    tags=["Chatbot"],
)

app.include_router(
    health.router,
    prefix="/v1",
    tags=["Health"],
)

app.include_router(system.router)
