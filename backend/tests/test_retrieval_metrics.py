
from math import log2

import pytest

from app.ai_engineering.legal_rag.evaluation_metrics import (
    discounted_cumulative_gain,
    evaluate_ranking,
)


def test_discounted_cumulative_gain():

    grades = [2, 1, 0]

    expected = 3 + 1 / log2(3)

    assert discounted_cumulative_gain(
        grades
    ) == pytest.approx(expected)


def test_normal_ranking():

    judgments = {
        "A": 0,
        "B": 1,
        "C": 2,
        "D": 0,
        "F": 2,
    }

    ranked_ids = ["A", "B", "C", "X", "D"]

    result = evaluate_ranking(
        ranked_ids,
        judgments,
        k=5,
    )

    assert result.precision == pytest.approx(0.4)

    assert result.recall == pytest.approx(2 / 3)

    assert result.hit == 1.0

    assert result.reciprocal_rank == 0.5

    expected_dcg = 1 / log2(3) + 3 / log2(4)

    expected_idcg = 3 + 3 / log2(3) + 1 / log2(4)

    assert result.ndcg == pytest.approx(
        expected_dcg / expected_idcg
    )

    assert result.retrieved_count == 5

    assert result.relevant_retrieved_count == 2

    assert result.known_relevant_count == 3

    assert result.judged_count == 4

    assert result.judgment_coverage == pytest.approx(0.8)


def test_perfect_ranking():

    judgments = {
        "A": 2,
        "B": 2,
        "C": 1,
    }

    result = evaluate_ranking(
        ["A", "B", "C"],
        judgments,
        k=3,
    )

    assert result.precision == 1.0
    assert result.recall == 1.0
    assert result.hit == 1.0
    assert result.reciprocal_rank == 1.0
    assert result.ndcg == pytest.approx(1.0)
    assert result.judgment_coverage == 1.0


def test_no_relevant_results():

    result = evaluate_ranking(
        ["A", "B"],
        {"A": 0, "B": 0, "C": 2},
        k=2,
    )

    assert result.precision == 0.0
    assert result.recall == 0.0
    assert result.hit == 0.0
    assert result.reciprocal_rank == 0.0
    assert result.ndcg == 0.0


def test_no_known_relevant_documents():

    result = evaluate_ranking(
        ["A", "B"],
        {"A": 0, "B": 0},
        k=2,
    )

    assert result.precision == 0.0
    assert result.recall is None
    assert result.hit == 0.0
    assert result.reciprocal_rank == 0.0
    assert result.ndcg is None


def test_empty_ranking():

    result = evaluate_ranking(
        [],
        {"A": 2},
        k=5,
    )

    assert result.precision == 0.0
    assert result.recall == 0.0
    assert result.hit == 0.0
    assert result.reciprocal_rank == 0.0
    assert result.ndcg == 0.0
    assert result.retrieved_count == 0
    assert result.judgment_coverage is None


def test_fewer_results_than_k():

    result = evaluate_ranking(
        ["A", "B"],
        {"A": 2, "B": 1},
        k=5,
    )

    assert result.precision == pytest.approx(0.4)
    assert result.recall == 1.0
    assert result.ndcg == pytest.approx(1.0)


def test_cutoff_is_respected():

    result = evaluate_ranking(
        ["A", "B", "C"],
        {"A": 0, "B": 0, "C": 2},
        k=2,
    )

    assert result.hit == 0.0
    assert result.recall == 0.0
    assert result.retrieved_count == 2


def test_unjudged_documents():

    result = evaluate_ranking(
        ["A", "X"],
        {"A": 2},
        k=2,
    )

    assert result.precision == 0.5
    assert result.recall == 1.0
    assert result.judgment_coverage == 0.5


def test_duplicate_ids_rejected():

    with pytest.raises(ValueError, match="duplicate"):

        evaluate_ranking(
            ["A", "A"],
            {"A": 2},
            k=2,
        )


@pytest.mark.parametrize("k", [0, -1, 1.5, True])
def test_invalid_k(k):

    with pytest.raises(ValueError):

        evaluate_ranking(
            ["A"],
            {"A": 2},
            k=k,
        )


@pytest.mark.parametrize("grade", [-1, 3, None, 1.5, True])
def test_invalid_relevance_grade(grade):

    with pytest.raises(ValueError):

        evaluate_ranking(
            ["A"],
            {"A": grade},
            k=1,
        )
