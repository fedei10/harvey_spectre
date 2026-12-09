"""Hybrid fusion and result diversity (roadmap H02–H07). Pure ranking math
over `LegalSearchHit` lists; the retrievers in `retrieval.py` call it."""
import re
from collections.abc import Sequence

from app.schemas.legal_search import LegalSearchHit

WORD = re.compile(r"\w+")


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[LegalSearchHit]], k: int = 60, weights: Sequence[float] | None = None,
) -> list[LegalSearchHit]:
    """H02: score = Σ w / (k + rank). Rank-only, so BM25 and cosine scales never mix."""
    weights = weights or [1.0] * len(rankings)
    scores: dict[str, float] = {}
    first: dict[str, LegalSearchHit] = {}
    for weight, ranking in zip(weights, rankings):
        for rank, hit in enumerate(ranking, start=1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + weight / (k + rank)
            first.setdefault(hit.chunk_id, hit)
    return _ordered(scores, first)


def weighted_score_fusion(
    rankings: Sequence[Sequence[LegalSearchHit]], weights: Sequence[float],
) -> list[LegalSearchHit]:
    """H03: min-max normalize each list's scores, then a weighted sum."""
    scores: dict[str, float] = {}
    first: dict[str, LegalSearchHit] = {}
    for weight, ranking in zip(weights, rankings):
        if not ranking:
            continue
        values = [h.score for h in ranking]
        low, span = min(values), (max(values) - min(values)) or 1.0
        for hit in ranking:
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + weight * (hit.score - low) / span
            first.setdefault(hit.chunk_id, hit)
    return _ordered(scores, first)


def _ordered(scores: dict[str, float], hits: dict[str, LegalSearchHit]) -> list[LegalSearchHit]:
    return [
        hits[chunk].model_copy(update={"score": score})
        for chunk, score in sorted(scores.items(), key=lambda item: -item[1])
    ]


def deduplicate(hits: Sequence[LegalSearchHit]) -> list[LegalSearchHit]:
    """H04: the corpus republishes texts (errata, sommaires); keep the best-ranked copy."""
    seen: set[str] = set()
    kept = []
    for hit in hits:
        key = " ".join(WORD.findall(hit.original_text.casefold()))[:2000]
        if key not in seen:
            seen.add(key)
            kept.append(hit)
    return kept


def adaptive_weights(has_reference: bool) -> tuple[float, float]:
    """H05: (lexical, dense). Exact references are a lexical job; descriptive
    questions lean on meaning. Starting points, to be tuned on the dev split."""
    return (0.8, 0.2) if has_reference else (0.5, 0.5)


def _tokens(hit: LegalSearchHit) -> set[str]:
    return set(WORD.findall(hit.original_text.casefold()))


def maximal_marginal_relevance(hits: Sequence[LegalSearchHit], top_k: int, balance: float = 0.7) -> list[LegalSearchHit]:
    """H06: trade relevance (rank) against overlap with what is already chosen.
    Word-set Jaccard stands in for embeddings so it works for every retriever."""
    if not hits:
        return []
    relevance = {h.chunk_id: 1.0 - i / len(hits) for i, h in enumerate(hits)}
    tokens = {h.chunk_id: _tokens(h) for h in hits}
    chosen: list[LegalSearchHit] = []
    remaining = list(hits)
    while remaining and len(chosen) < top_k:
        def value(hit: LegalSearchHit) -> float:
            overlap = max(
                (len(tokens[hit.chunk_id] & tokens[c.chunk_id]) / (len(tokens[hit.chunk_id] | tokens[c.chunk_id]) or 1)
                 for c in chosen), default=0.0,
            )
            return balance * relevance[hit.chunk_id] - (1 - balance) * overlap
        best = max(remaining, key=value)
        chosen.append(best)
        remaining.remove(best)
    return chosen
