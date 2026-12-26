"""Phases IV–V: embedding cache, kNN requests, fusion, diversity, reranking."""
import asyncio
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import numpy as np
import pytest

from app.schemas.legal_search import LegalSearchHit
from app.infrastructure.embeddings import CachedEmbedder
from app.infrastructure.model_server import RemoteModels
from app.ai_engineering.legal_rag import dense, fusion
from app.ai_engineering.legal_rag.retrieval import DenseLegalRetriever, HybridLegalRetriever, RerankingRetriever


class HashEmbedder:
    """Deterministic offline stand-in for a model; counts calls."""
    name, dimensions = "hash", 8

    def __init__(self):
        self.documents = 0

    def embed_documents(self, texts):
        self.documents += len(texts)
        return np.stack([self.embed_query(t) for t in texts])

    def embed_query(self, text):
        vector = np.random.default_rng(abs(hash(text)) % 2**32).random(8).astype(np.float32)
        return vector / np.linalg.norm(vector)


def hit(chunk: str, score: float = 1.0, parent: str = "P", text: str | None = None) -> LegalSearchHit:
    return LegalSearchHit(
        chunk_id=chunk, parent_id=parent, score=score, kind="article", original_text=text or f"texte {chunk}",
        publication_year=2000, jort_number="1", source_path="x", page_range=[1], source_line_ranges=[],
    )


def test_cache_embeds_each_text_once():
    with tempfile.TemporaryDirectory() as directory:
        inner = HashEmbedder()
        cached = CachedEmbedder(inner, Path(directory) / "v.sqlite")
        first = cached.embed_documents(["a", "b", "a"])
        second = CachedEmbedder(inner, Path(directory) / "v.sqlite").embed_documents(["b", "a", "c"])
        assert inner.documents == 3 + 1  # "a" twice in the first call, then only "c"
        np.testing.assert_allclose(first[0], second[1])
        assert len(asyncio.run(asyncio.to_thread(cached.embed_documents, ["a"]))) == 1  # dense_tools does this


def test_knn_request_is_filtered_and_mapping_is_quantized_cosine():
    clause = dense.knn_clause(np.ones(4), k=10)
    assert clause["num_candidates"] == 100 and {"term": {"collection": "legal"}} in clause["filter"]
    mapping = dense.vector_mapping(384)["embedding"]
    assert (mapping["dims"], mapping["similarity"], mapping["index_options"]["type"]) == (384, "cosine", "int8_hnsw")
    assert dense.embedding_text("Loi n° 1", "Art. 3", "Titre I").startswith("Loi n° 1\nTitre I\n")


@pytest.mark.asyncio
async def test_dense_retriever_sends_knn_without_query():
    client = AsyncMock()
    client.search.return_value = {"hits": {"hits": []}}
    await DenseLegalRetriever(client, "idx", HashEmbedder()).search("licenciement", top_k=4)
    kwargs = client.search.await_args.kwargs
    assert "query" not in kwargs and kwargs["knn"]["k"] == 4 and len(kwargs["knn"]["query_vector"]) == 8


def test_rrf_rewards_agreement_and_weights_shift_it():
    lexical, semantic = [hit("a"), hit("b"), hit("c")], [hit("c"), hit("d"), hit("a")]
    assert [h.chunk_id for h in fusion.reciprocal_rank_fusion([lexical, semantic])][:2] == ["a", "c"]
    assert fusion.reciprocal_rank_fusion([lexical, semantic], weights=[0.1, 1.0])[0].chunk_id == "c"
    weighted = fusion.weighted_score_fusion([[hit("a", 10), hit("b", 0)], [hit("b", 0.9), hit("a", 0.1)]], [0.5, 0.5])
    assert {h.chunk_id: round(h.score, 2) for h in weighted} == {"a": 0.5, "b": 0.5}


def test_dedup_and_mmr():
    same = [hit("a", text="Le texte."), hit("b", text="le  TEXTE"), hit("c", text="Autre chose")]
    assert [h.chunk_id for h in fusion.deduplicate(same)] == ["a", "c"]
    near = [hit("a", text="un deux trois quatre"), hit("b", text="un deux trois quatre cinq"), hit("c", text="six sept")]
    assert [h.chunk_id for h in fusion.maximal_marginal_relevance(near, 2, balance=0.5)] == ["a", "c"]


class Fixed:
    def __init__(self, hits):
        self.hits, self.calls = hits, []

    async def search(self, query, top_k=5):
        self.calls.append(top_k)
        return self.hits[:top_k]


@pytest.mark.asyncio
async def test_hybrid_runs_both_and_prefers_lexical_for_references():
    lexical = Fixed([hit("law", parent="L"), hit("x", parent="X")])
    semantic = Fixed([hit("meaning", parent="M"), hit("law", parent="L")])
    retriever = HybridLegalRetriever(lexical, semantic, depth=20)
    assert [h.chunk_id for h in await retriever.search("loi n° 99-71", top_k=2)] == ["law", "x"]
    assert (lexical.calls, semantic.calls) == ([2], [])  # a reference never pays for vectors
    assert [h.chunk_id for h in await retriever.search("droits du locataire", top_k=2)] == ["law", "meaning"]
    assert (lexical.calls, semantic.calls) == ([2, 20], [20])


class Broken:
    async def search(self, query, top_k=5):
        raise ConnectionError

    def score(self, query, texts):
        raise ConnectionError


@pytest.mark.asyncio
async def test_missing_models_fall_back_to_lexical_but_lexical_errors_surface():
    lexical = Fixed([hit("a"), hit("b", parent="B")])
    hybrid = HybridLegalRetriever(lexical, Broken())
    assert [h.chunk_id for h in await hybrid.search("droits du locataire", top_k=2)] == ["a", "b"]
    reranked = RerankingRetriever(hybrid, Broken())
    assert [h.chunk_id for h in await reranked.search("droits du locataire", top_k=1)] == ["a"]
    with pytest.raises(ConnectionError):
        await HybridLegalRetriever(Broken(), lexical).search("droits du locataire")


def test_remote_models_speak_to_the_model_server():
    def answer(request):
        return httpx.Response(200, json={"vector": [1.0, 0.0]} if request.url.path == "/embed" else {"scores": [0.5]})
    models = RemoteModels("http://models", transport=httpx.MockTransport(answer))
    assert models.embed_query("q") == [1.0, 0.0] and models.score("q", ["t"]) == [0.5]


class LengthReranker:
    name = "length"

    def score(self, query, texts):
        return [float(len(t)) for t in texts]


@pytest.mark.asyncio
async def test_reranker_reorders_depth_and_applies_threshold():
    first = Fixed([hit("short", text="a"), hit("long", text="a much longer text"), hit("mid", text="medium")])
    ranked = await RerankingRetriever(first, LengthReranker(), depth=3).search("q", top_k=2)
    assert [h.chunk_id for h in ranked] == ["long", "mid"] and first.calls == [3]
    kept = await RerankingRetriever(first, LengthReranker(), depth=3, min_score=8).search("q", top_k=5)
    assert [h.chunk_id for h in kept] == ["long"]
