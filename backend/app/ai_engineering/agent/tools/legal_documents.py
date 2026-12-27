import logging

from langgraph.prebuilt import ToolRuntime
from app.ai_engineering.agent.tools.legal_search import index_of
from app.ai_engineering.agent.tools.provision_context import tool_context, user_question
from app.ai_engineering.legal_rag.ingestion_policy import is_arabic_dominant
from app.ai_engineering.legal_rag.provisions import provision_refs
from app.ai_engineering.legal_rag.corpus.references import find_instruments

from elasticsearch import AsyncElasticsearch, ConnectionError, ConnectionTimeout, NotFoundError
from langchain_core.tools import BaseTool, ToolException, tool
from pydantic import BaseModel, Field, field_validator, model_validator

from app.ai_engineering.legal_rag.code_names import find_codes, later_versions, own_article
from app.ai_engineering.legal_rag.context_builder import build_legal_context
from app.ai_engineering.legal_rag.corpus.references import canonical_article
from app.ai_engineering.legal_rag.lexical import YEAR, article_variants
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
    code_name: str | None = Field(
        default=None,
        max_length=150,
        description="Code named by the user, with article_number: \"code du travail\", "
                    "\"code des sociétés commerciales\", \"Constitution de 2022\".",
    )
    jort_number: str | None = Field(
        default=None, max_length=20, description="Journal officiel (JORT) issue number."
    )
    publication_year: int | None = Field(
        default=None, ge=1850, le=2100, description="Year of publication in the JORT."
    )
    top_k: int = Field(default=5, ge=1, le=10)

    @field_validator("law_number", "article_number", "code_name", "jort_number", mode="before")
    @classmethod
    def blank_is_none(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def require_reference(self):
        if not (self.law_number or self.article_number or self.jort_number or self.publication_year):
            raise ValueError("Give at least one reference field.")
        if self.code_name and not self.article_number:
            raise ValueError("A code_name needs an article_number.")
        # An article number alone matches every text that has that article.
        if self.article_number and not (self.law_number or self.jort_number or self.code_name):
            raise ValueError("An article number needs a law_number, code_name or jort_number.")
        return self


def _unavailable(exc: Exception) -> ToolException:
    logger.warning("Legal index unavailable (%s)", type(exc).__name__)
    return ToolException("The indexed legal sources are currently unavailable.")


def create_read_legal_document_tool(client: AsyncElasticsearch, index_name: str, arabic=None) -> BaseTool:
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
            hits = await fetch_neighbor_chunks(
                client, index_of(citation_id, index_name, arabic), citation_id, before, after)
        except (ConnectionError, ConnectionTimeout, NotFoundError) as exc:
            raise _unavailable(exc) from exc
        return build_legal_context(hits)

    read_legal_document.handle_tool_error = True
    return read_legal_document


def create_lookup_legal_reference_tool(client: AsyncElasticsearch, index_name: str, arabic=None) -> BaseTool:
    @tool("lookup_legal_reference", args_schema=LookupLegalReferenceInput, response_format="content_and_artifact")
    async def lookup_legal_reference(
        law_number: str | None = None,
        article_number: str | None = None,
        code_name: str | None = None,
        jort_number: str | None = None,
        publication_year: int | None = None,
        top_k: int = 5,
        runtime: ToolRuntime = None,
    ) -> tuple[str, str | None]:
        """
        Find legal texts by exact reference: law or decree number, article
        number, JORT issue or publication year.

        Use this when the user cites a specific reference (for example
        "article 5 de la loi n° 99-71"). For a code or the Constitution, give
        code_name and article_number: inspect both the original text and any
        change evidence returned. Do not assume the newest passage applies.
        For a numbered instrument, copy the
        number format used in earlier evidence. If nothing matches, fall
        back to search_legal_documents with a text query. Newest
        publications come first; that is not proof the text is in force.
        """
        question = user_question(runtime)
        refs = set()
        any_of = None
        codes = find_codes(code_name) if code_name else ()
        if code_name and (codes or not law_number):  # a law number is enough on its own
            if not codes:
                raise ToolException("Unknown code name. Use search_legal_documents with the article and the code.")
            labels = article_variants(canonical_article(article_number))
            years = tuple(int(y) for y in YEAR.findall(code_name))
            any_of = [clause for code in codes
                      for clause in (own_article(code, labels, years), *later_versions(code, labels))]
            refs = provision_refs(codes, [article_number])
            if refs:
                any_of.append({"terms": {"provision_refs": sorted(refs)}})
            article_number = None
        elif article_number:
            labels = article_variants(canonical_article(article_number))
            any_of = [{"terms": {"article_number": labels}}]
            article_number = None

        # The human question supplies the instrument type without changing tool arguments.
        kinds = {i.type for i in find_instruments(question) if law_number and
                 i.number in {law_number, "19" + law_number}}
        try:
            references = {
                "law_number": law_number,
                "article_number": article_number,
                "jort_number": jort_number,
                "publication_year": publication_year,
            }
            size = max(top_k, 20) if refs or kinds else top_k
            hits = await lookup_legal_references(client, index_name, references, size, any_of)
            if arabic is not None and is_arabic_dominant(question):
                if not hits and law_number:  # some laws are only in the Arabic edition
                    hits = await lookup_legal_references(client, arabic.index_name, references, size, any_of)
                hits = await arabic.in_arabic(hits)
        except (ConnectionError, ConnectionTimeout, NotFoundError) as exc:
            raise _unavailable(exc) from exc
        if len(kinds) == 1:
            hits.sort(key=lambda h: (h.document_type or "").replace("-", "_").replace(" ", "_") not in kinds)
        return tool_context(hits, refs, question or code_name or "", top_k)

    lookup_legal_reference.handle_tool_error = True
    return lookup_legal_reference
