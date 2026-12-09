"""Phase II evaluation: splits, act-level metrics, qrels remapping, statistics."""
import random
from types import SimpleNamespace

import pytest

from app.schemas.legal_segment import LegalSegment
from app.schemas.retrieval_evaluation import EvaluationQuestion
from app.ai_engineering.legal_rag.evaluation import benchmark, statistics
from app.ai_engineering.legal_rag.evaluation.evaluator import evaluate_retriever

A1 = "journal-officiel/fr/1999/061:L10:article:L20:1"
A2 = "journal-officiel/fr/1999/061:L10:article:L30:1"
B1 = "journal-officiel/fr/1999/061:L90:article:L95:1"


def test_split_is_stable_and_roughly_balanced():
    ids = [f"Q{i}" for i in range(400)]
    splits = [benchmark.assign_split(i) for i in ids]
    assert splits == [benchmark.assign_split(i) for i in ids]
    assert 150 < splits.count("test") < 250


def test_parent_level_collapses_chunks_of_one_act():
    ranked, grades = benchmark.to_parent_level([A1, A2, B1], {A2: 2, B1: 0})
    assert ranked == ["journal-officiel/fr/1999/061:L10", "journal-officiel/fr/1999/061:L90"]
    assert grades == {"journal-officiel/fr/1999/061:L10": 2, "journal-officiel/fr/1999/061:L90": 0}


def test_pool_and_hard_negatives():
    assert benchmark.unjudged([A1, A2, B1], {A1: 2}, depth=2) == [A2]
    assert benchmark.hard_negatives([A1, B1, A2], {B1: 0, A2: 0}, depth=2) == [B1]


def test_remap_qrels_follows_content_and_reports_changed_text():
    old = {A1: "h1", A2: "h2", B1: "h3"}
    new = {"renamed": "h1", A2: "h2", B1: "changed"}
    remapped, lost = benchmark.remap_qrels({"Q": {A1: 2, A2: 1, B1: 0}}, old, new)
    assert remapped == {"Q": {"renamed": 2, A2: 1}}
    assert lost == [("Q", B1)]


def test_known_item_question_from_an_article():
    segment = LegalSegment(
        id=A1, parent_id="journal-officiel/fr/1999/061:L10", part=1, corpus="journal-officiel", kind="article",
        lang="fr", text_lang="fr", year=1999, issue="061", source_path="x.md", page_range=[1, 1],
        source_line_ranges=[dict(page=1, start_line=1, end_line=2)], instrument_type="decret",
        instrument_number="99-71", article_label="premier", text="Article premier. — Texte.",
    )
    question = benchmark.known_item_question(segment, random.Random(0))
    assert question.expected_evidence == A1 and question.source == "known_item"
    assert "décret n° 99-71" in question.query and "premier" in question.query.lower()
    assert benchmark.known_item_question(segment.model_copy(update={"instrument_number": None}), random.Random(0)) is None


def test_bootstrap_and_paired_test():
    interval = statistics.bootstrap_interval([0.0, 1.0] * 50)
    assert interval.low < 0.5 < interval.high
    better = statistics.paired_randomization_p([0.0] * 30, [1.0] * 30)
    assert better < 0.01
    assert statistics.paired_randomization_p([0.5] * 10, [0.5] * 10) == 1.0


def report(values):
    return {"results": [{"query_id": f"Q{i}", "metrics": {"ndcg": v}} for i, v in enumerate(values)]}


def test_regression_needs_a_confident_drop():
    worse = statistics.compare_reports(report([1.0] * 30), report([0.0] * 30), metrics=("ndcg",))
    assert [c.metric for c in statistics.regressions(worse, tolerance=0.02)] == ["ndcg"]
    noisy = statistics.compare_reports(report([1.0, 0.0] * 3), report([0.0, 1.0] * 3), metrics=("ndcg",))
    assert statistics.regressions(noisy, tolerance=0.02) == []


class FakeRetriever:
    async def search(self, query, top_k=5):
        hit = lambda chunk, score: SimpleNamespace(chunk_id=chunk, title=None, score=score)
        return [hit(A1, 9.0), hit(A2, 8.0), hit(B1, 7.0)][:top_k]


@pytest.mark.asyncio
async def test_evaluator_reports_act_level_language_and_unanswerable():
    questions = [
        EvaluationQuestion(id="Q1", query="loi", category="exact_reference", expected_evidence="x"),
        EvaluationQuestion(id="Q2", query="impôt sur la lune", category="natural_language",
                           expected_evidence="none", answerable=False),
    ]
    result = await evaluate_retriever(FakeRetriever(), questions, {"Q1": {A2: 2}}, k=3, warmup=1)
    assert result["aggregate"]["question_count"] == 1
    assert result["aggregate_parent"]["reciprocal_rank"] == 1.0  # A2's act is ranked first
    assert result["aggregate"]["reciprocal_rank"] == 0.5
    assert result["unanswerable"] == {"count": 1, "top_scores": [9.0]}
    assert set(result["by_language"]) == {"fr"}
