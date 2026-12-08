import logging

from elasticsearch import AsyncElasticsearch, ConnectionError, ConnectionTimeout, NotFoundError
from langchain_core.tools import BaseTool, ToolException, tool
from pydantic import BaseModel, Field, field_validator, model_validator

from app.ai_engineering.legal_rag.context_builder import build_legal_context
from app.infrastructure.elasticsearch.search import (
    fetch_neighbor_chunks,
    lookup_legal_references,
)

logger = logging.getLogger(__name__)


class ReadLegalDocumentInput(BaseModel):
    citation_id: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="A citation_id returned by a legal search or lookup.",
    )
    before: int = Field(default=2, ge=0, le=5, description="Chunks to read before it.")
    after: int = Field(default=2, ge=0, le=5, description="Chunks to read after it.")

    @field_validator("citation_id", mode="before")
    @classmethod
    def strip_id(cls, value):
        return value.strip() if isinstance(value, str) else value


class LookupLegalReferenceInput(BaseModel):
    law_number: str | None = Field(
        default=None,
        max_length=50,
        description="Law or decree number exactly as written in evidence, e.g. 99-71.",
    )
    article_number: str | None = Field(
        default=None, max_length=20, description="Article number, e.g. 5."
    )
    jort_number: str | None = Field(
        default=None, max_length=20, description="Journal officiel (JORT) issue number."
    )
    publication_year: int | None = Field(
        default=None, ge=1850, le=2100, description="Year of publication in the JORT."
    )
    top_k: int = Field(default=5, ge=1, le=10)

    @field_validator("law_number", "article_number", "jort_number", mode="before")
    @classmethod
    def blank_is_none(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def require_reference(self):
        if not (self.law_number or self.article_number or self.jort_number or self.publication_year):
            raise ValueError("Give at least one reference field.")
        # An article number alone matches every text that has that article.
        if self.article_number and not (self.law_number or self.jort_number):
            raise ValueError("An article number needs a law_number or jort_number.")
        return self


def _unavailable(exc: Exception) -> ToolException:
    logger.warning("Legal index unavailable (%s)", type(exc).__name__)
    return ToolException("The indexed legal sources are currently unavailable.")


def create_read_legal_document_tool(client: AsyncElasticsearch, index_name: str) -> BaseTool:
    @tool("read_legal_document", args_schema=ReadLegalDocumentInput)
    async def read_legal_document(citation_id: str, before: int = 2, after: int = 2) -> str:
        """
        Read a retrieved legal passage in its surrounding context.

        Use this after search_legal_documents or lookup_legal_reference when
        a passage is cut off, when you need the full article, or when the
        neighbouring articles of the same text matter. Returns the passage
        and its neighbours from the same document, in reading order, with
        the same citation fields as a search.
        """
        try:
            hits = await fetch_neighbor_chunks(client, index_name, citation_id, before, after)
        except (ConnectionError, ConnectionTimeout, NotFoundError) as exc:
            raise _unavailable(exc) from exc
        return build_legal_context(hits)

    read_legal_document.handle_tool_error = True
    return read_legal_document


def create_lookup_legal_reference_tool(client: AsyncElasticsearch, index_name: str) -> BaseTool:
    @tool("lookup_legal_reference", args_schema=LookupLegalReferenceInput)
    async def lookup_legal_reference(
        law_number: str | None = None,
        article_number: str | None = None,
        jort_number: str | None = None,
        publication_year: int | None = None,
        top_k: int = 5,
    ) -> str:
        """
        Find legal texts by exact reference: law or decree number, article
        number, JORT issue or publication year.

        Use this when the user cites a specific reference (for example
        "article 5 de la loi n° 99-71"). Matching is exact, so copy the
        number format used in earlier evidence. If nothing matches, fall
        back to search_legal_documents with a text query. Newest
        publications come first; that is not proof the text is in force.
        """
        try:
            hits = await lookup_legal_references(
                client,
                index_name,
                {
                    "law_number": law_number,
                    "article_number": article_number,
                    "jort_number": jort_number,
                    "publication_year": publication_year,
                },
                top_k,
            )
        except (ConnectionError, ConnectionTimeout, NotFoundError) as exc:
            raise _unavailable(exc) from exc
        return build_legal_context(hits)

    lookup_legal_reference.handle_tool_error = True
    return lookup_legal_reference
