"""Phase X scoring: faithfulness, citations, abstention matrix, robustness."""
from app.ai_engineering.legal_rag.evaluation.end_to_end import EndToEndCase, consistency, perturb, score_run, summarize


def state(status="answered", cited=("a",), unsupported=(), relevance=1.0, answer="Le loyer est révisé [a].", retrievals=1):
    return {"status": status, "answer": answer, "retrievals": retrievals, "llm_calls": 1,
            "trace": [{"node": "route"}, {"node": "retrieve"}, {"node": "rewrite"}, {"node": "retrieve"}],
            "verification": {"cited": list(cited), "unsupported_sentences": list(unsupported), "unknown_citations": [],
                             "relevance": relevance, "grounded": not unsupported}}


def test_scores_an_answered_case():
    case = EndToEndCase(id="1", question="révision du loyer", expected_citations=["a", "z"],
                        must_mention=["loyer révisé"], forbidden_instruments=["loi n° 2001-3"])
    score = score_run(case, state(), 120.0)
    assert (score["status_correct"], score["citation_recall"], score["legal_accuracy"], score["temporal_accuracy"]) == (True, 1.0, 1.0, 1.0)
    assert score["faithfulness"] == 1.0 and score["loops"] == 1


def test_abstention_matrix_and_summary():
    unanswerable = EndToEndCase(id="2", question="voitures volantes", expected_status="abstained")
    wrong = score_run(unanswerable, state(), 10)
    right = score_run(unanswerable, state(status="abstained", cited=()), 10)
    summary = summarize([wrong, right])
    assert (summary["false_answers"], summary["status_correct"]) == (1, 0.5)


def test_robustness_variants_and_consistency():
    variants = perturb("Que prévoit l'article 32 du décret n° 73-53 ?")
    assert variants["no_accents"] == "Que prevoit l'article 32 du decret n° 73-53 ?"
    assert "73-53" in variants["typo"] and variants["typo"] != "Que prévoit l'article 32 du décret n° 73-53 ?"
    assert consistency(state(cited=("a", "b")), state(cited=("a",))) == 0.5
    assert consistency(state(), state(status="abstained")) == 0.0
