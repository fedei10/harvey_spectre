from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import system
from app.api.v1 import chatbot, health
from app.ai_engineering.agent.graph import build_graph
from app.infrastructure.postgres.checkpoint import postgres_checkpointer
from app.core.config import settings
from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    elasticsearch_client = create_elasticsearch_client()
    try:
        app.state.elasticsearch = elasticsearch_client
        async with postgres_checkpointer(setup=True) as saver:
            app.state.graph = build_graph(saver)
            yield

    finally:
        await elasticsearch_client.close()


app = FastAPI(
    lifespan=lifespan,
    title=settings.APP_NAME,
    description="LangGrap",
    version=settings.APP_VERSION,
)
app.include_router(chatbot.router, prefix="/v1", tags=["Chatbot"])
app.include_router(health.router, prefix="/v1", tags=["Health"])
app.include_router(system.router)
