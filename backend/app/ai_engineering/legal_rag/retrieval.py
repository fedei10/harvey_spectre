
from elasticsearch import AsyncElasticsearch

from app.schemas.legal_search import LegalSearchHit

from app.infrastructure.elasticsearch.search import (
    execute_bm25_search,
)


class BM25LegalRetriever:

    def __init__(
        self,
        client: AsyncElasticsearch,
        index_name: str,
    ):

        self.client = client
        self.index_name = index_name

    async def search(
        self,
        query: str,
        top_k: int = 5,
    ) -> list[LegalSearchHit]:

        query = query.strip()

        if not query:
            raise ValueError(
                "Search query cannot be empty."
            )

        if not 1 <= top_k <= 50:
            raise ValueError(
                "top_k must be between 1 and 50."
            )

        return await execute_bm25_search(
            client=self.client,
            index_name=self.index_name,
            query=query,
            top_k=top_k,
        )
