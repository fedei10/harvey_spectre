import asyncio
import inspect
import logging
import re


from elasticsearch import AsyncElasticsearch

from app.schemas.legal_search import LegalSearchHit

from app.infrastructure.elasticsearch.search import (
    execute_bm25_search,
    execute_query,
    fetch_arabic_editions,
)

from app.ai_engineering.legal_rag.dense import knn_clause

from app.ai_engineering.legal_rag.fusion import (
    DENSE_WEIGHTS,
    deduplicate,
    maximal_marginal_relevance,
    reciprocal_rank_fusion,
    weighted_score_fusion,
)

from app.ai_engineering.legal_rag.lexical import (
    LexicalConfig,
    analyze_query,
    build_lexical_query,
    diversify,
)


logger = logging.getLogger("legal_rag.retrieval")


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


class LexicalLegalRetriever:
    """Phase III retriever: reference-aware BM25 with phrases, synonyms,
    fuzzy matching, metadata boosts and per-act diversity."""

    def __init__(
        self,
        client: AsyncElasticsearch,
        index_name: str,
        config: LexicalConfig | None = None,
    ):
        self.client = client
        self.index_name = index_name
        self.config = config or LexicalConfig()

    async def search(self, query: str, top_k: int = 5, filters: list[dict] | None = None) -> list[LegalSearchHit]:
        query = query.strip()
        if not query:
            raise ValueError("Search query cannot be empty.")
        if not 1 <= top_k <= 100:
            raise ValueError("top_k must be between 1 and 100.")
        analysis = analyze_query(query, self.config)
        # Over-fetch so diversity can drop repeats without shortening the list.
        size = top_k * 3 if self.config.max_per_parent else top_k
        hits = await execute_query(
            self.client, self.index_name, build_lexical_query(analysis, self.config, filters), size,
        )
        return diversify(hits, top_k, self.config.max_per_parent)


class DenseLegalRetriever:
    """Phase IV retriever: filtered approximate kNN over chunk embeddings."""

    def __init__(self, client: AsyncElasticsearch, index_name: str, embedder, num_candidates: int | None = None):
        self.client = client
        self.index_name = index_name
        self.embedder = embedder
        self.num_candidates = num_candidates

    async def search(self, query: str, top_k: int = 5, filters: list[dict] | None = None) -> list[LegalSearchHit]:
        query = query.strip()
        if not query:
            raise ValueError("Search query cannot be empty.")
        # Local models are CPU/GPU bound: keep the event loop free.
        vector = await asyncio.to_thread(self.embedder.embed_query, query)
        return await execute_query(
            self.client, self.index_name, None, top_k,
            knn=knn_clause(vector, top_k, self.num_candidates, filters),
        )


class HybridLegalRetriever:
    """Phase V: lexical and dense in parallel (H01), fused (H02/H03),
    deduplicated (H04), weighted by query type (H05), diversified (H06/H07)."""

    def __init__(self, lexical, dense, depth: int = 50, fusion: str = "rrf",
                 max_per_parent: int | None = 2, mmr: bool = False,
                 weights: tuple[float, float] = DENSE_WEIGHTS):
        self.weights = weights
        self.lexical = lexical
        self.dense = dense
        self.depth = depth
        self.fusion = fusion
        self.max_per_parent = max_per_parent
        self.mmr = mmr

    async def search(self, query: str, top_k: int = 5, filters: list[dict] | None = None) -> list[LegalSearchHit]:
        extra = {"filters": filters} if filters else {}
        analysis = analyze_query(query)
        if analysis.law_numbers or analysis.articles:
            # An exact reference is a lexical job: same results as without vectors.
            return await self.lexical.search(query, top_k=top_k, **extra)
        lexical_hits, dense_hits = await asyncio.gather(
            self.lexical.search(query, top_k=self.depth, **extra),
            self.dense.search(query, top_k=self.depth, **extra),
            return_exceptions=True,
        )
        if isinstance(lexical_hits, BaseException):
            raise lexical_hits
        if isinstance(dense_hits, BaseException):
            logger.warning("dense search skipped error=%s", type(dense_hits).__name__)
            return await self.lexical.search(query, top_k=top_k, **extra)
        weights = self.weights
        if self.fusion == "weighted":
            fused = weighted_score_fusion([lexical_hits, dense_hits], weights)
        else:
            fused = reciprocal_rank_fusion([lexical_hits, dense_hits], weights=weights)
        fused = deduplicate(fused)
        if self.mmr:
            fused = maximal_marginal_relevance(fused, top_k * 3)
        return diversify(fused, top_k, self.max_per_parent)


# "الفصول 14 و15" without a law number names no text, and the French index cannot match it.
ARABIC_ARTICLES = re.compile(r"(?:ال)?(?:فصل|فصول|مادة|مواد)(?:\s+و?\d+)+")
ARABIC_ONLY = {"term": {"fr_missing": True}}


class ArabicGapDense:
    """The dense search, plus the laws whose French text is missing from the corpus.

    One multilingual model embeds both editions, so the scores compare. The rest
    of the Arabic edition stays out: it only covers recent laws, and ranking it
    against the French one pushed the older governing law down (measured)."""

    def __init__(self, dense, arabic: DenseLegalRetriever):
        self.dense, self.arabic = dense, arabic

    async def search(self, query: str, top_k: int = 5, filters: list[dict] | None = None) -> list[LegalSearchHit]:
        extra = {"filters": filters} if filters else {}
        hits, gaps = await asyncio.gather(
            self.dense.search(query, top_k=top_k, **extra),
            self.arabic.search(query, top_k=top_k, filters=[ARABIC_ONLY, *(filters or [])]),
            return_exceptions=True,
        )
        if isinstance(hits, BaseException):
            raise hits
        if isinstance(gaps, BaseException):
            logger.warning("arabic search skipped error=%s", type(gaps).__name__)
            return hits
        return sorted([*hits, *gaps], key=lambda hit: -hit.score)[:top_k]


class ArabicEditionRetriever:
    """For questions asked in Arabic: `base` ranks, then each result is shown in
    its official Arabic wording when it exists. Older laws stay in French.

    The agent searches in French. Its translation can lose the term an
    Arabic-only law uses, so such a law also joins when it ranks among the best
    `question_depth` meanings for the user's own question. Fusing the two whole
    rankings was worse at every weight (measured)."""

    def __init__(self, base, gaps: ArabicGapDense, client: AsyncElasticsearch, index_name: str, question_depth: int = 10):
        self.base, self.gaps, self.arabic = base, gaps, gaps.arabic
        self.client, self.index_name = client, index_name
        self.question_depth = question_depth

    async def search(self, query: str, top_k: int = 5, question: str | None = None) -> list[LegalSearchHit]:
        numbers = analyze_query(query).law_numbers
        if not numbers:
            query = ARABIC_ARTICLES.sub(" ", query).strip() or query
        hits = list(await self.base.search(query, top_k=top_k))  # the cache keeps its own list
        if question and not numbers and self.question_depth:
            try:
                nearest = await self.gaps.search(question[:500], top_k=self.question_depth)
            except Exception as error:
                logger.warning("arabic search skipped error=%s", type(error).__name__)
                nearest = []
            known = {hit.chunk_id for hit in hits}
            for rank, hit in enumerate(nearest):
                if "/ar/" in hit.source_path and hit.chunk_id not in known:
                    hits.insert(rank, hit)
            hits = hits[:top_k]
        if numbers and not any(hit.law_number in numbers for hit in hits):
            try:
                hits = [*await self.arabic.search(query, top_k, [{"terms": {"law_number": list(numbers)}}]), *hits][:top_k]
            except Exception as error:
                logger.warning("arabic search skipped error=%s", type(error).__name__)
        return await self.in_arabic(hits)

    async def in_arabic(self, hits: list[LegalSearchHit]) -> list[LegalSearchHit]:
        """Swap each French passage for its Arabic edition; keep its amendment links."""
        try:
            editions = await fetch_arabic_editions(self.client, self.index_name, [hit.chunk_id for hit in hits])
        except Exception as error:
            logger.warning("arabic editions skipped error=%s", type(error).__name__)
            return hits
        return [editions[hit.chunk_id].model_copy(update={"score": hit.score, "provision_links": hit.provision_links})
                if hit.chunk_id in editions else hit for hit in hits]


class RerankingRetriever:
    """Phase V: rerank the first stage's top `depth` with a cross-encoder
    (R01, R04) and drop results under `min_score` (R05)."""

    def __init__(self, first_stage, reranker, depth: int = 30, min_score: float | None = None,
                 skip_references: bool = True):
        self.first_stage = first_stage
        self.reranker = reranker
        self.depth = depth
        self.min_score = min_score
        # Measured (R02): mMiniLM reranking lowered reference-lookup nDCG@5
        # 0.958 -> 0.911 at ~1.6 s/query on CPU; reference queries keep the
        # first-stage order.
        self.skip_references = skip_references

    async def search(self, query: str, top_k: int = 5) -> list[LegalSearchHit]:
        if self.skip_references:
            analysis = analyze_query(query)
            if analysis.law_numbers or analysis.articles:
                return await self.first_stage.search(query, top_k=top_k)
        candidates = await self.first_stage.search(query, top_k=self.depth)
        if not candidates:
            return []
        texts = [f"{h.title or ''}\n{h.original_text}" for h in candidates]
        try:
            scores = await asyncio.to_thread(self.reranker.score, query, texts)
        except Exception as error:
            logger.warning("reranking skipped error=%s", type(error).__name__)
            return candidates[:top_k]
        ranked = sorted(
            (h.model_copy(update={"score": float(s)}) for h, s in zip(candidates, scores)),
            key=lambda h: -h.score,
        )
        if self.min_score is not None:
            ranked = [h for h in ranked if h.score >= self.min_score]
        return ranked[:top_k]


class PlannedRetriever:
    """Phase VI: run every search of a `QueryPlan` in parallel (Q05) and fuse
    them with RRF; the first (standalone) query weighs most."""

    def __init__(self, base, generate=None, history_provider=None):
        self.base = base
        self.generate = generate
        self.history_provider = history_provider or (lambda: [])
        self.filters_supported = "filters" in inspect.signature(base.search).parameters
        self.last_plan = None

    async def search(self, query: str, top_k: int = 5) -> list[LegalSearchHit]:
        from app.ai_engineering.legal_rag.query_intelligence import plan_query

        plan = await plan_query(query, self.history_provider(), self.generate)
        self.last_plan = plan  # read by the research trace (A18)
        searches = plan.searches or [query]
        # Q09: only base retrievers that take filters get the publication window.
        extra = {"filters": plan.temporal.filters()} if plan.temporal.filters() and self.filters_supported else {}
        rankings = await asyncio.gather(*(self.base.search(s, top_k=top_k * 2, **extra) for s in searches))
        weights = [1.0] + [0.6] * (len(rankings) - 1)
        return reciprocal_rank_fusion(rankings, weights=weights)[:top_k]
