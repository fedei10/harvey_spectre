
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
    create_official_search_tool,
    create_web_search_tool,
)
from app.ai_engineering.agent.tools.legal_documents import (
    create_lookup_legal_reference_tool,
    create_read_legal_document_tool,
)
from app.ai_engineering.agent.tools.web_page import (
    create_fetch_web_page_tool,
)

from redis import asyncio as aioredis

from app.ai_engineering.agent.research import GradedRetriever
from app.infrastructure.redis.rate_limit import RateLimiter

from app.ai_engineering.legal_rag.resilience import (
    CachedRetriever,
    CircuitBreakerRetriever,
    InstrumentedRetriever,
)

from app.ai_engineering.legal_rag.retrieval import (
    BM25LegalRetriever,
    LexicalLegalRetriever,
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
from app.infrastructure.providers.web_page import SafeWebPageFetcher
from app.infrastructure.postgres.conversations import ConversationStore
from app.infrastructure.postgres.feedback import FeedbackStore
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver


@asynccontextmanager
async def lifespan(app: FastAPI):

    elasticsearch_client = create_elasticsearch_client()

    try:

        app.state.elasticsearch = elasticsearch_client

        # Phase XI: per-user chat limits; Redis when reachable, local otherwise.
        app.state.rate_limiter = None
        if settings.CHAT_RATE_LIMIT_PER_MINUTE > 0:
            redis_client = aioredis.Redis(
                host=settings.REDIS_HOST, port=settings.REDIS_PORT, password=settings.REDIS_PASSWORD,
                username="default", socket_connect_timeout=0.5, socket_timeout=0.5,
            )
            app.state.rate_limiter = RateLimiter(settings.CHAT_RATE_LIMIT_PER_MINUTE, redis=redis_client)

        elasticsearch_settings = ElasticsearchSettings()

        # Initialize the legal retriever.

        retriever_class = (
            LexicalLegalRetriever
            if elasticsearch_settings.LEGAL_RETRIEVER == "lexical"
            else BM25LegalRetriever
        )

        retriever = retriever_class(
            client=elasticsearch_client,
            index_name=(
                elasticsearch_settings.ELASTICSEARCH_INDEX
            ),
        )

        # Phase XI: fail fast when Elasticsearch is down, measure, then cache.
        retriever = InstrumentedRetriever(CircuitBreakerRetriever(retriever))
        app.state.retrieval_metrics = retriever

        if elasticsearch_settings.LEGAL_SEARCH_CACHE_SECONDS > 0:
            retriever = CachedRetriever(retriever, ttl=elasticsearch_settings.LEGAL_SEARCH_CACHE_SECONDS)

        if elasticsearch_settings.LEGAL_RESEARCH_GRADING:
            retriever = GradedRetriever(retriever)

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

        index_name = elasticsearch_settings.ELASTICSEARCH_INDEX

        # Centralized tool registry.

        tools = [
            legal_search_tool,
            create_lookup_legal_reference_tool(elasticsearch_client, index_name),
            create_read_legal_document_tool(elasticsearch_client, index_name),
            web_search_tool,
            create_official_search_tool(web_search_client),
            create_fetch_web_page_tool(
                SafeWebPageFetcher(timeout=settings.WEB_SEARCH_TIMEOUT)
            ),
        ]

        # Compile the agent graph.

        async with postgres_checkpointer(
            setup=True,
        ) as saver:

            # Feedback and the conversation index share the checkpoint pool;
            # offline savers have none.
            app.state.feedback = None
            app.state.conversations = None
            if isinstance(saver, AsyncPostgresSaver):
                app.state.feedback = FeedbackStore(saver.conn)
                await app.state.feedback.setup()
                app.state.conversations = ConversationStore(saver.conn)
                await app.state.conversations.setup()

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
