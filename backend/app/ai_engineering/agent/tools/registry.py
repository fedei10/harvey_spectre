"""The chat agent's tools, built once for the API and for offline evaluation."""
from elasticsearch import AsyncElasticsearch
from langchain_core.tools import BaseTool

from app.ai_engineering.agent.tools.article_history import create_article_history_tool
from app.ai_engineering.agent.tools.legal_documents import (
    create_lookup_legal_reference_tool,
    create_read_legal_document_tool,
)
from app.ai_engineering.agent.tools.legal_search import create_legal_search_tool
from app.ai_engineering.agent.tools.letter import prepare_letter
from app.ai_engineering.agent.tools.web_page import create_fetch_web_page_tool
from app.ai_engineering.agent.tools.web_search import (
    create_official_search_tool,
    create_web_search_tool,
)
from app.core.config import settings
from app.infrastructure.providers.freellm_search import FreeLLMSearchClient
from app.infrastructure.providers.web_page import SafeWebPageFetcher


def create_chat_tools(
    elasticsearch_client: AsyncElasticsearch,
    index_name: str,
    retriever,
    arabic=None,
) -> list[BaseTool]:
    web_search_client = FreeLLMSearchClient(
        base_url=settings.FREELLMAPI_BASE_URL,
        api_key=settings.FREELLMAPI_API_KEY.get_secret_value(),
        timeout=settings.WEB_SEARCH_TIMEOUT,
    )
    return [
        create_legal_search_tool(
            retriever=retriever, client=elasticsearch_client, index_name=index_name, arabic=arabic
        ),
        create_lookup_legal_reference_tool(elasticsearch_client, index_name, arabic),
        create_read_legal_document_tool(elasticsearch_client, index_name, arabic),
        create_article_history_tool(elasticsearch_client, index_name),
        prepare_letter,
        create_web_search_tool(client=web_search_client),
        create_official_search_tool(web_search_client),
        create_fetch_web_page_tool(
            SafeWebPageFetcher(timeout=settings.WEB_SEARCH_TIMEOUT)
        ),
    ]
