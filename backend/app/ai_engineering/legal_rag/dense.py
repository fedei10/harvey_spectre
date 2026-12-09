"""Dense retrieval rules (roadmap V04, V07–V10): what text is embedded, and
how a kNN request is shaped. No model or network code here."""
from typing import Any

LEGAL_FILTER = {"term": {"collection": "legal"}}


def embedding_text(title: str | None, text: str, context: str | None = None, max_chars: int = 6000) -> str:
    """Contextual chunk text: the act title (and heading path) anchors an
    article like "Art. 3 — Le ministre est chargé de l'exécution" that is
    meaningless alone. The tokenizer truncates further to the model limit."""
    head = "\n".join(part for part in (title, context) if part)
    body = f"{head}\n{text}" if head else text
    return body[:max_chars]


def knn_clause(
    vector, k: int, num_candidates: int | None = None, filters: list[dict[str, Any]] | None = None,
    field: str = "embedding",
) -> dict[str, Any]:
    """Filtered approximate kNN (HNSW). `num_candidates` trades recall for latency."""
    return {
        "field": field,
        "query_vector": [float(x) for x in vector],
        "k": k,
        "num_candidates": num_candidates or max(100, k * 10),
        "filter": [LEGAL_FILTER, *(filters or [])],
    }


def vector_mapping(dimensions: int, quantization: str = "int8_hnsw") -> dict[str, Any]:
    """V07/V08/V12: cosine HNSW; int8 quantization stores 4× less memory at a
    small recall cost — measure with V13 before choosing `hnsw` or `bbq_hnsw`."""
    return {
        "embedding": {
            "type": "dense_vector", "dims": dimensions, "index": True, "similarity": "cosine",
            "index_options": {"type": quantization, "m": 16, "ef_construction": 100},
        },
        "embedding_model": {"type": "keyword"},
    }
