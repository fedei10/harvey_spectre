
from app.schemas.legal_search import LegalSearchHit

from app.ai_engineering.legal_rag.evaluation.evaluator import (
    LegalRetriever,
)

from app.ai_engineering.legal_rag.query_normalization import (
    normalize_legal_query,
)


class QueryNormalizedRetriever:

    def __init__(self, retriever: LegalRetriever):

        self._retriever = retriever

    async def search(
        self,
        query: str,
        top_k: int = 5,
    ) -> list[LegalSearchHit]:

        normalized_query = normalize_legal_query(query)

        return await self._retriever.search(
            query=normalized_query,
            top_k=top_k,
        )
