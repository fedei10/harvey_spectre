"""Phase VI: language, intent, temporal window, coreference, ambiguity, planning."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from app.ai_engineering.legal_rag import query_intelligence as qi
from app.ai_engineering.legal_rag.retrieval import PlannedRetriever


def test_language_and_intent():
    assert qi.detect_language("ما هي شروط الطلاق ؟") == "ar"
    cases = {
        "Loi n° 2016-71": "exact_reference",
        "Bonjour !": "greeting",
        "Quelle est la sanction pour fraude fiscale ?": "penalty",
        "Comment créer une association ?": "procedure",
        "Cette loi est-elle toujours en vigueur ?": "temporal",
        "Qu'est-ce qu'un bail commercial ?": "definition",
        "Quels sont les droits du locataire ?": "rights_obligations",
        "Le régime fiscal des exportateurs": "legal_question",
    }
    for text, intent in cases.items():
        assert qi.classify_intent(text) == intent, text


def test_temporal_window():
    assert qi.temporal_constraint("textes avant 2011").filters() == [{"range": {"publication_year": {"lte": 2010}}}]
    window = qi.temporal_constraint("depuis 2014, est-ce en vigueur ?")
    assert (window.year_from, window.current) == (2014, True)
    assert qi.temporal_constraint("le régime en 2015").year_to == 2015
    assert qi.temporal_constraint("le régime fiscal").filters() == []


def test_conversation_reference_resolution_and_ambiguity():
    query, inherited = qi.resolve_references("Que dit son article 5 ?", ["Parle-moi de la loi n° 2016-71 du 3 août 2016"])
    assert inherited == "loi n° 2016-71 du 3 août 2016" and query.endswith("(loi n° 2016-71 du 3 août 2016)")
    assert qi.resolve_references("Que dit la loi ?", ["bonjour"]) == ("Que dit la loi ?", None)
    assert qi.ambiguity("la loi ?", "legal_question")
    assert qi.ambiguity("Quels sont les droits du locataire ?", "rights_obligations") is None


def test_arabic_terms_reach_the_french_corpus():
    assert qi.translate_terms("ما هي عقوبة طرد عامل حسب مجلة الشغل") == "code du travail licenciement travailleur sanction"
    assert qi.translate_terms("الفصل 5 من القانون عدد 71 لسنة 2016").startswith("loi n° 2016-71 article 5")


@pytest.mark.asyncio
async def test_plan_uses_model_rewrites_and_survives_model_failures():
    async def model(prompt):
        return "voici: " + json.dumps({
            "standalone": "conditions de licenciement d'un salarié", "rewrites": ["licenciement motif réel et sérieux"],
            "sub_questions": [], "step_back": "rupture du contrat de travail", "hypothetical_article": "Art. 14 ...",
        })
    plan = await qi.plan_query("Je peux virer mon employé ?", generate=model)
    assert plan.searches == ["conditions de licenciement d'un salarié", "licenciement motif réel et sérieux", "rupture du contrat de travail"]
    assert plan.use_hyde and qi.hyde_text(plan) == "Art. 14 ..."

    async def slow(prompt):
        await asyncio.sleep(1)
    fallback = await qi.plan_query("Je peux licencier mon employé ?", generate=slow, timeout=0.01)
    assert fallback.searches == ["Je peux licencier mon employé ?"] and "TimeoutError" in fallback.notes[-1]

    reference = await qi.plan_query("loi n° 2016-71", generate=model)
    assert reference.searches == ["loi n° 2016-71"]  # references never go through the model
    assert (await qi.plan_query("Merci !")).searches == []


class Recorder:
    def __init__(self):
        self.calls = []

    async def search(self, query, top_k=5, filters=None):
        self.calls.append((query, filters))
        hit = SimpleNamespace(chunk_id=query, score=1.0)
        hit.model_copy = lambda update: SimpleNamespace(chunk_id=query, **update)
        return [hit]


@pytest.mark.asyncio
async def test_planned_retriever_fuses_searches_and_passes_the_window():
    base = Recorder()
    retriever = PlannedRetriever(base, history_provider=lambda: ["loi n° 2016-71"])
    hits = await retriever.search("Que dit cette loi avant 2020 ?")
    assert base.calls == [("Que dit cette loi avant 2020 ? (loi n° 2016-71)", [{"range": {"publication_year": {"lte": 2019}}}])]
    assert hits[0].chunk_id.endswith("(loi n° 2016-71)") and retriever.last_plan.intent == "temporal"
