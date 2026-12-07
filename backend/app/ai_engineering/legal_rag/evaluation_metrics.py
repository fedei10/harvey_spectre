
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import log2


@dataclass(frozen=True)
class RetrievalMetrics:

    k: int

    precision: float
    recall: float | None
    hit: float
    reciprocal_rank: float
    ndcg: float | None

    retrieved_count: int
    relevant_retrieved_count: int
    known_relevant_count: int

    judged_count: int
    judgment_coverage: float | None


def discounted_cumulative_gain(
    grades: Sequence[int],
) -> float:

    return sum(
        (2 ** grade - 1) / log2(rank + 1)
        for rank, grade in enumerate(grades, start=1)
    )


def evaluate_ranking(
    ranked_ids: Sequence[str],
    judgments: Mapping[str, int],
    k: int = 5,
) -> RetrievalMetrics:

    if type(k) is not int or k <= 0:
        raise ValueError("k must be a positive integer.")

    if len(ranked_ids) != len(set(ranked_ids)):
        raise ValueError("Ranking contains duplicate IDs.")

    if any(
        type(grade) is not int or grade not in (0, 1, 2)
        for grade in judgments.values()
    ):
        raise ValueError(
            "Relevance grades must be integers from 0 to 2."
        )

    top_ids = ranked_ids[:k]

    grades = [
        judgments.get(chunk_id, 0)
        for chunk_id in top_ids
    ]

    relevant_retrieved = sum(
        grade > 0 for grade in grades
    )

    known_relevant = sum(
        grade > 0 for grade in judgments.values()
    )

    # Precision@K
    precision = relevant_retrieved / k

    # Recall@K
    recall = (
        relevant_retrieved / known_relevant
        if known_relevant > 0
        else None
    )

    # Hit@K
    hit = float(relevant_retrieved > 0)

    # Reciprocal Rank@K
    reciprocal_rank = 0.0

    for rank, grade in enumerate(grades, start=1):

        if grade > 0:
            reciprocal_rank = 1.0 / rank
            break

    # nDCG@K
    dcg = discounted_cumulative_gain(grades)

    ideal_grades = sorted(
        judgments.values(),
        reverse=True,
    )[:k]

    idcg = discounted_cumulative_gain(ideal_grades)

    ndcg = dcg / idcg if idcg > 0 else None

    # Judgment coverage
    judged_count = sum(
        chunk_id in judgments
        for chunk_id in top_ids
    )

    judgment_coverage = (
        judged_count / len(top_ids)
        if top_ids
        else None
    )

    return RetrievalMetrics(
        k=k,
        precision=precision,
        recall=recall,
        hit=hit,
        reciprocal_rank=reciprocal_rank,
        ndcg=ndcg,
        retrieved_count=len(top_ids),
        relevant_retrieved_count=relevant_retrieved,
        known_relevant_count=known_relevant,
        judged_count=judged_count,
        judgment_coverage=judgment_coverage,
    )
