
import logging

from langgraph.prebuilt import ToolRuntime
from app.ai_engineering.agent.tools.provision_context import tool_context, user_question
from app.ai_engineering.legal_rag.provisions import question_refs

from elasticsearch import AsyncElasticsearch, ConnectionError, ConnectionTimeout, NotFoundError
from langchain_core.tools import BaseTool, ToolException, tool

from app.ai_engineering.legal_rag.ingestion_policy import is_arabic_dominant
from app.ai_engineering.legal_rag.lexical import STATUTES
from app.infrastructure.elasticsearch.search import fetch_neighbor_chunks

from pydantic import BaseModel, Field, field_validator

from app.ai_engineering.legal_rag.evaluation.evaluator import (
    LegalRetriever,
)

logger = logging.getLogger(__name__)


class LegalSearchInput(BaseModel):

    query: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description=(
            "A focused search query about Tunisian law, "
            "preferably written in French."
        ),
    )

    top_k: int = Field(
        default=5,
        ge=1,
        le=10,
        description=(
            "Number of legal segments to retrieve."
        ),
    )

    @field_validator("query", mode="before")
    @classmethod
    def normalize_query(cls, value):

        if isinstance(value, str):
            return value.strip()

        return value


def index_of(citation_id: str, index_name: str, arabic) -> str:
    """The index that holds a passage: the Arabic edition has its own."""
    return arabic.index_name if arabic is not None and "/ar/" in citation_id else index_name


async def _neighbor_chunks(client: AsyncElasticsearch, index_name: str, hits: list, arabic=None) -> list:
    """The articles around the best statute found.

    A search shows at most two passages per act, which can hide the next
    article, the one that states the duration or the penalty.
    """
    anchor = next((hit for hit in hits if hit.document_type in STATUTES and hit.kind == "article"), None)
    if anchor is None:
        return []
    try:
        around = await fetch_neighbor_chunks(
            client, index_of(anchor.chunk_id, index_name, arabic), anchor.chunk_id, before=1, after=3)
    except (ConnectionError, ConnectionTimeout, NotFoundError):
        return []
    shown = {hit.chunk_id for hit in hits}
    return [hit for hit in around if hit.chunk_id not in shown]


def create_legal_search_tool(
    retriever: LegalRetriever,
    client: AsyncElasticsearch | None = None,
    index_name: str | None = None,
    arabic=None,
) -> BaseTool:

    @tool(
        "search_legal_documents",
        args_schema=LegalSearchInput,
        response_format="content_and_artifact",
    )
    async def search_legal_documents(
        query: str,
        top_k: int = 5,
        runtime: ToolRuntime = None,
    ) -> tuple[str, str | None]:
        """
        Search the Tunisian legal knowledge base for
        legislation, decrees, legal articles and decisions.

        Use this tool when answering questions about
        Tunisian laws, legal obligations, rights,
        regulations or specific legal references.

        Formulate focused search queries in French.

        Returns legal evidence with citation identifiers,
        original text, publication year, JORT issue,
        source paths and page references.

        Retrieved documents may be historical, incomplete
        or no longer in force. Retrieval does not establish
        current legal validity.
        """

        question = user_question(runtime) or query
        # The agent searches in French; the question's language decides the edition.
        source, extra = retriever, {}
        if arabic is not None and is_arabic_dominant(question):
            source, extra = arabic, {"question": question}
        try:
            hits = await source.search(query=query, top_k=top_k, **extra)
            hits = hits[:top_k]
            if client is not None and index_name:
                # Extra context after the results, never instead of one.
                around = await _neighbor_chunks(client, index_name, hits, arabic)
                hits = [*hits, *(await arabic.in_arabic(around) if source is arabic else around)]
        except (ConnectionError, ConnectionTimeout, NotFoundError) as exc:
            logger.warning("Legal search unavailable (%s)", type(exc).__name__)
            raise ToolException("The indexed legal sources are currently unavailable.") from exc

        return tool_context(hits, question_refs(query), question, len(hits))

    search_legal_documents.handle_tool_error = True
    return search_legal_documents
