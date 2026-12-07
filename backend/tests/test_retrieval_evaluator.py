
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.schemas.retrieval_evaluation import (
    EvaluationQuestion,
)

from app.ai_engineering.legal_rag.evaluation.evaluator import (
    percentile,
    aggregate_metrics,
    evaluate_retriever,
    load_qrels,
)


def test_percentile():

    values = [10, 20, 30, 40, 50]

    assert percentile(values, 0) == 10

    assert percentile(values, 50) == 30

    assert percentile(values, 95) == pytest.approx(48)

    assert percentile(values, 100) == 50


def test_empty_percentile():

    with pytest.raises(ValueError):

        percentile([], 50)


def test_aggregate_excludes_undefined_values():

    results = [
        {
            "metrics": {
                "precision": 0.5,
                "recall": 1.0,
                "hit": 1.0,
                "reciprocal_rank": 1.0,
                "ndcg": 1.0,
                "judgment_coverage": 1.0,
                "known_relevant_count": 1,
            },
            "latency_ms": 10.0,
        },
        {
            "metrics": {
                "precision": 0.0,
                "recall": None,
                "hit": 0.0,
                "reciprocal_rank": 0.0,
                "ndcg": None,
                "judgment_coverage": 1.0,
                "known_relevant_count": 0,
            },
            "latency_ms": 20.0,
        },
    ]

    result = aggregate_metrics(results)

    assert result["precision"] == 0.25
    assert result["recall"] == 1.0
    assert result["recall_query_count"] == 1
    assert result["precision_query_count"] == 2
    assert result["ndcg"] == 1.0
    assert result["hit"] == 0.5
    assert result["latency_ms"]["mean"] == 15.0
    assert result["questions_without_known_positives"] == 1


def test_duplicate_qrels_rejected(tmp_path):

    path = tmp_path / "qrels.jsonl"

    line = (
        '{"query_id":"Q001",'
        '"chunk_id":"A","relevance":2}\n'
    )

    path.write_text(
        line + line,
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate"):

        load_qrels(path)


@pytest.mark.asyncio
async def test_evaluate_retriever():

    question = EvaluationQuestion(
        id="Q001",
        query="Protection des données personnelles",
        category="legal_concept",
        expected_evidence="Relevant legal provisions",
        discovery_queries=["Alternative query"],
    )

    retriever = SimpleNamespace(
        search=AsyncMock(
            return_value=[
                SimpleNamespace(
                    chunk_id="A",
                    title="Relevant law",
                    score=10.0,
                ),
                SimpleNamespace(
                    chunk_id="B",
                    title="Unjudged document",
                    score=5.0,
                ),
            ]
        )
    )

    report = await evaluate_retriever(
        retriever=retriever,
        questions=[question],
        qrels={"Q001": {"A": 2}},
        k=2,
    )

    retriever.search.assert_awaited_once_with(
        query=question.query,
        top_k=2,
    )

    metrics = report["results"][0]["metrics"]

    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 1.0
    assert metrics["ndcg"] == 1.0
    assert metrics["judgment_coverage"] == 0.5

    assert report["results"][0]["ranking"][1][
        "relevance"
    ] is None

    assert "legal_concept" in report["by_category"]


@pytest.mark.asyncio
async def test_missing_qrels_rejected():

    question = EvaluationQuestion(
        id="Q001",
        query="Legal question",
        category="legal_concept",
        expected_evidence="Legal evidence",
    )

    retriever = SimpleNamespace(
        search=AsyncMock()
    )

    with pytest.raises(ValueError, match="Qrels mismatch"):

        await evaluate_retriever(
            retriever=retriever,
            questions=[question],
            qrels={},
            k=5,
        )

    retriever.search.assert_not_awaited()
