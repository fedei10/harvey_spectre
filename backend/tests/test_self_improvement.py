"""Phase XII: gaps, official-only candidates, approval before staging, queue."""
import pytest

from app.ai_engineering.legal_rag import improvement as imp
from app.repositories.improvement import ImprovementRepository
from app.schemas.retrieval_evaluation import EvaluationQuestion


def test_rewordings_share_a_gap_and_priorities_add_up():
    gaps = {}
    imp.record_signal(gaps, "Quelle loi encadre les cryptomonnaies ?", "abstained")
    imp.record_signal(gaps, "cryptomonnaies : quelle loi les encadre", "downvote")
    (gap,) = gaps.values()
    assert gap.signals == {"abstained": 1, "downvote": 1} and gap.priority == 5.0
    gap.status = "resolved"
    imp.record_signal(gaps, "Quelle loi encadre les cryptomonnaies ?", "abstained")
    assert gap.status == "open"


def test_signals_from_end_to_end_runs():
    scores = [{"question": "a b", "status": "abstained"}, {"question": "c d", "status": "answered", "grounded": False},
              {"question": "e f", "status": "answered", "grounded": True}]
    assert imp.signals_from_e2e(scores) == [("a b", "abstained"), ("c d", "unverified")]


def test_only_official_unseen_urls_become_candidates_and_staging_needs_approval():
    gap = imp.Gap("k", "q")
    results = [{"url": "https://www.legislation.tn/fr/detailtexte/loi-2018", "title": "Loi"},
               {"url": "https://blog.example.com/loi", "title": "Blog"},
               {"url": "https://legislation.tn.evil.com/x", "title": "Spoof"},
               {"url": "https://www.iort.gov.tn/known", "title": "Known"}]
    (candidate,) = imp.candidates_from_search(gap, results, known_urls={"https://www.iort.gov.tn/known"})
    assert candidate.url.startswith("https://www.legislation.tn")
    with pytest.raises(PermissionError):
        imp.staged_segment(candidate, "t", "x", "now")
    candidate.status = "approved"
    segment = imp.staged_segment(candidate, "Loi 2018", "texte", "2026-12-08")
    assert segment["corpus"] == "web-official" and "needs_legal_review" in segment["review_flags"]


def test_annotation_queue_validates_as_evaluation_questions():
    feedback = [{"rating": -1, "question": "Délai de préavis du bail ?", "comment": "incomplet"},
                {"rating": 1, "question": "ok"}]
    gaps = {}
    imp.record_signal(gaps, "Délai de préavis du bail ?", "abstained")   # same need: listed once
    imp.record_signal(gaps, "Taxe sur les NFT", "abstained")
    queue = imp.annotation_queue(feedback, list(gaps.values()))
    assert [q["query"] for q in queue] == ["Délai de préavis du bail ?", "Taxe sur les NFT"]
    for row in queue:
        EvaluationQuestion.model_validate(row)


def test_repository_round_trip(tmp_path):
    repo = ImprovementRepository(tmp_path)
    gaps = {}
    imp.record_signal(gaps, "question", "downvote")
    repo.save_gaps(gaps)
    repo.save_candidates([imp.Candidate("k", "https://legislation.tn/a", "t", "s")])
    assert repo.gaps().keys() == gaps.keys() and repo.candidates()[0].status == "pending"
