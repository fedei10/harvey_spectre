
from langchain_core.tools import BaseTool, tool

from pydantic import BaseModel, Field, field_validator

from app.ai_engineering.legal_rag.retrieval import (
    BM25LegalRetriever,
)

from app.ai_engineering.legal_rag.context_builder import (
    build_legal_context,
)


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


def create_legal_search_tool(
    retriever: BM25LegalRetriever,
) -> BaseTool:

    @tool(
        "search_legal_documents",
        args_schema=LegalSearchInput,
    )
    async def search_legal_documents(
        query: str,
        top_k: int = 5,
    ) -> str:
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

        hits = await retriever.search(
            query=query,
            top_k=top_k,
        )

        return build_legal_context(hits)

    return search_legal_documents
