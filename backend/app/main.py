
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.infrastructure.telemetry import RequestTelemetry, RetrievalTelemetry, tracing
from app.api import system
from app.api.v1 import admin, chatbot, health, profile

from app.core.config import settings
from app.core.data_config import ElasticsearchSettings

from app.ai_engineering.agent.graph import build_graph
from app.ai_engineering.agent.tools.registry import create_chat_tools


from redis import asyncio as aioredis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from app.ai_engineering.agent.research import GradedRetriever
from app.infrastructure.model_server import RemoteModels
from app.infrastructure.redis.rate_limit import RateLimiter

from app.ai_engineering.legal_rag.resilience import (
    CachedRetriever,
    CircuitBreakerRetriever,
    InstrumentedRetriever,
)

from app.ai_engineering.legal_rag.retrieval import (
    ArabicEditionRetriever,
    ArabicGapDense,
    BM25LegalRetriever,
    DenseLegalRetriever,
    HybridLegalRetriever,
    LexicalLegalRetriever,
    RerankingRetriever,
)

from app.infrastructure.postgres.checkpoint import (
    postgres_checkpointer,
)

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)
from app.infrastructure.postgres.conversations import ConversationStore
from app.infrastructure.postgres.feedback import FeedbackStore
from app.infrastructure.postgres.admin import AdminStore
from app.infrastructure.postgres.profiles import ProfileStore
from app.infrastructure.postgres.signals import SignalStore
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
                retry=Retry(NoBackoff(), 0),  # the limiter has a local fallback
            )
            app.state.rate_limiter = RateLimiter(settings.CHAT_RATE_LIMIT_PER_MINUTE, redis=redis_client)

        elasticsearch_settings = ElasticsearchSettings()

        # Initialize the legal retriever.

        retriever_class = (
            BM25LegalRetriever
            if elasticsearch_settings.LEGAL_RETRIEVER == "bm25"
            else LexicalLegalRetriever
        )

        retriever = retriever_class(
            client=elasticsearch_client,
            index_name=(
                elasticsearch_settings.ELASTICSEARCH_INDEX
            ),
        )

        arabic = None
        if elasticsearch_settings.LEGAL_RETRIEVER == "hybrid":
            models = RemoteModels(elasticsearch_settings.MODEL_SERVER_URL, elasticsearch_settings.MODEL_SERVER_TIMEOUT)
            dense = DenseLegalRetriever(elasticsearch_client, elasticsearch_settings.LEGAL_VECTOR_INDEX, models)
            dense = CircuitBreakerRetriever(dense, threshold=3)
            if elasticsearch_settings.LEGAL_ARABIC_INDEX:
                edition = DenseLegalRetriever(elasticsearch_client, elasticsearch_settings.LEGAL_ARABIC_INDEX, models)
                gaps = ArabicGapDense(dense, edition)
                arabic = ArabicEditionRetriever(
                    CircuitBreakerRetriever(HybridLegalRetriever(retriever, gaps)), gaps, elasticsearch_client,
                    elasticsearch_settings.LEGAL_ARABIC_INDEX,
                )
            retriever = HybridLegalRetriever(retriever, dense)
            if elasticsearch_settings.LEGAL_RERANK:
                retriever = RerankingRetriever(retriever, models)

        # Phase XI: fail fast when Elasticsearch is down, measure, then cache.
        retriever = InstrumentedRetriever(CircuitBreakerRetriever(retriever))
        app.state.retrieval_metrics = retriever

        if elasticsearch_settings.LEGAL_SEARCH_CACHE_SECONDS > 0:
            retriever = CachedRetriever(retriever, ttl=elasticsearch_settings.LEGAL_SEARCH_CACHE_SECONDS)

        retriever = RetrievalTelemetry(retriever, app.state.retrieval_metrics)
        if elasticsearch_settings.LEGAL_RESEARCH_GRADING:
            retriever = GradedRetriever(retriever)

        tools = create_chat_tools(
            elasticsearch_client,
            elasticsearch_settings.ELASTICSEARCH_INDEX,
            retriever,
            arabic,
        )

        # Compile the agent graph.

        async with postgres_checkpointer(
            setup=True,
        ) as saver:

            # Feedback and the conversation index share the checkpoint pool;
            # offline savers have none.
            app.state.feedback = None
            app.state.conversations = None
            app.state.signals = None
            app.state.admin = None
            app.state.profiles = None
            if isinstance(saver, AsyncPostgresSaver):
                app.state.feedback = FeedbackStore(saver.conn)
                await app.state.feedback.setup()
                app.state.conversations = ConversationStore(saver.conn)
                await app.state.conversations.setup()
                app.state.signals = SignalStore(saver.conn)
                await app.state.signals.setup()
                app.state.admin = AdminStore(saver.conn)
                await app.state.admin.setup()
                app.state.profiles = ProfileStore(saver.conn)
                await app.state.profiles.setup()

            app.state.graph = build_graph(
                checkpointer=saver,
                tools=tools,
            )

            with tracing() as tracer:
                app.state.tracer = tracer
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

app.include_router(
    admin.router,
    prefix="/v1",
    tags=["Admin"],
)

app.include_router(profile.router, prefix="/v1", tags=["Profile"])
app.include_router(system.router)
app.add_middleware(RequestTelemetry)
