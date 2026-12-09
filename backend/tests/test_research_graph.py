"""Phase VII research graph and the evidence judges it relies on."""
import asyncio
import json

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import NodeCancelledError
from langgraph.types import Command

from app.schemas.legal_search import LegalSearchHit
from app.ai_engineering.agent.research import Budget, GradedRetriever, build_research_graph
from app.ai_engineering.legal_rag.evidence import rule_grade, sufficient, verify_answer

LAW = "journal-officiel/fr/2016/063:L10:article:L20:1"
BAIL = "journal-officiel/fr/1977/038:L115:article:L170:1"
NOISE = "journal-officiel/fr/1990/001:L5:article:L9:1"


def hit(chunk, text, law=None, article=None, title=None):
    return LegalSearchHit(chunk_id=chunk, parent_id=chunk.rsplit(":", 3)[0], score=1.0, kind="article",
                          title=title, law_number=law, article_number=article, original_text=text,
                          publication_year=2016, jort_number="63", source_path="x", page_range=[1], source_line_ranges=[])


LAW_HIT = hit(LAW, "Article 5. — Toute personne a droit à la protection de ses données.", "2016-71", "5", "Loi n° 2016-71")
BAIL_HIT = hit(BAIL, "Le locataire a droit au renouvellement du bail commercial et à une indemnité d'éviction.")
NOISE_HIT = hit(NOISE, "Nomination de M. X au grade d'ingénieur principal.")


class Scripted:
    """Returns one list per call, then repeats the last; can fail first."""
    def __init__(self, *responses, fail_first=False):
        self.responses, self.calls, self.fail_first = list(responses), [], fail_first

    async def search(self, query, top_k=5):
        self.calls.append(query)
        if self.fail_first:
            self.fail_first = False
            raise RuntimeError("elasticsearch down")
        return self.responses[min(len(self.calls) - 1, len(self.responses) - 1)]


def test_rule_grades_and_sufficiency():
    assert rule_grade("article 5 de la loi n° 2016-71", LAW_HIT).label == "relevant"
    assert rule_grade("article 9 de la loi n° 2016-71", LAW_HIT).label == "partial"
    assert rule_grade("droits du locataire bail commercial", NOISE_HIT).label == "irrelevant"
    grades = {"q": [rule_grade("droits du locataire bail commercial", BAIL_HIT)]}
    assert sufficient(grades) == (True, [])


def test_verifier_catches_invented_citations_and_unsupported_claims():
    good = verify_answer("droits du locataire", f"Le locataire a droit au renouvellement du bail commercial [{BAIL}].", [BAIL_HIT])
    assert good.grounded and good.relevance == 1.0
    bad = verify_answer("droits du locataire", f"Le locataire peut exiger une baisse annuelle du loyer de dix pour cent [{BAIL}]. Voir aussi [x:y].", [BAIL_HIT])
    assert bad.unknown_citations == ["x:y"] and bad.unsupported_sentences and not bad.grounded


async def run(graph, question, **state):
    return await graph.ainvoke({"question": question, **state}, {"configurable": {"thread_id": question}})


@pytest.mark.asyncio
async def test_reference_question_answers_from_graded_evidence():
    graph = build_research_graph(Scripted([LAW_HIT, NOISE_HIT]))
    state = await run(graph, "Que dit l'article 5 de la loi n° 2016-71 ?")
    assert state["status"] == "answered" and f"[{LAW}]" in state["answer"]
    assert [t["node"] for t in state["trace"]] == ["route", "retrieve", "grade", "answer", "verify", "finish"]


@pytest.mark.asyncio
async def test_corrective_rewrite_then_generated_answer():
    retriever = Scripted([NOISE_HIT], [BAIL_HIT])

    async def model(prompt):
        if "Reformule" in prompt:
            return "droits locataire bail commercial renouvellement"
        if "JSON" in prompt and "standalone" in prompt:
            return "pas du json"  # planner falls back to rules
        return f"Le locataire a droit au renouvellement du bail commercial [{BAIL}]."

    state = await run(build_research_graph(retriever, model), "Quels sont les droits du locataire commercial ?")
    assert state["status"] == "answered" and state["attempts"] == 1 and len(retriever.calls) == 2
    assert retriever.calls[1] == "droits locataire bail commercial renouvellement"
    assert state["verification"]["grounded"]


@pytest.mark.asyncio
async def test_reflection_fixes_an_invented_citation_once():
    answers = iter([f"Le locataire a droit au renouvellement [inventé:1].", f"Le locataire a droit au renouvellement du bail [{BAIL}]."])

    async def model(prompt):
        return "{}" if "standalone" in prompt or '"grades"' in prompt else next(answers)

    state = await run(build_research_graph(Scripted([BAIL_HIT]), model), "droits du locataire bail commercial renouvellement")
    assert state["reflections"] == 1 and state["verification"]["grounded"] and "inventé" not in state["answer"]


@pytest.mark.asyncio
async def test_abstains_when_nothing_relevant_survives_the_budget():
    retriever = Scripted([NOISE_HIT])
    state = await run(build_research_graph(retriever), "Quelle est la fiscalité des cryptomonnaies minées en orbite ?")
    assert state["status"] == "abstained" and "Je ne trouve pas" in state["answer"]
    assert len(retriever.calls) == 3  # first search + max_attempts=2 rewrites


@pytest.mark.asyncio
async def test_greeting_skips_retrieval_and_vague_question_asks_back():
    retriever = Scripted([LAW_HIT])
    assert (await run(build_research_graph(retriever), "Bonjour !"))["status"] == "greeting"
    vague = await run(build_research_graph(retriever), "la loi ?")
    assert vague["status"] == "clarify" and retriever.calls == []


@pytest.mark.asyncio
async def test_clarification_interrupt_resumes_with_the_users_answer():
    retriever = Scripted([LAW_HIT])
    graph = build_research_graph(retriever, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    paused = await graph.ainvoke({"question": "la loi ?", "allow_interrupt": True}, config)
    assert paused["__interrupt__"][0].value == {"clarification": "De quel texte (numéro, date ou sujet) parlez-vous ?"}
    done = await graph.ainvoke(Command(resume="loi n° 2016-71 article 5"), config)
    assert done["status"] == "answered" and retriever.calls


@pytest.mark.asyncio
async def test_checkpoint_recovery_resumes_after_a_crash():
    retriever = Scripted([LAW_HIT], fail_first=True)
    graph = build_research_graph(retriever, checkpointer=InMemorySaver(), top_k=3)
    config = {"configurable": {"thread_id": "crash"}}
    first = await graph.ainvoke({"question": "article 5 de la loi n° 2016-71"}, config)
    # The failed search is isolated (A05): the run continues, finds nothing, and corrects itself.
    assert first["status"] == "answered" and first["trace"][1]["errors"]


@pytest.mark.asyncio
async def test_resume_after_a_node_crash_does_not_redo_finished_steps():
    retriever = Scripted([BAIL_HIT])
    crashes = iter([True, False])

    async def model(prompt):
        if "standalone" in prompt or '"grades"' in prompt:
            return "{}"
        if next(crashes):
            raise asyncio.CancelledError  # the worker was stopped mid-answer
        return f"Le locataire a droit au renouvellement du bail commercial [{BAIL}]."

    graph = build_research_graph(retriever, model, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "resume"}}
    with pytest.raises((asyncio.CancelledError, NodeCancelledError)):
        await graph.ainvoke({"question": "droits du locataire bail commercial"}, config)
    state = await graph.ainvoke(None, config)  # A17: continue from the last checkpoint
    assert state["status"] == "answered" and len(retriever.calls) == 1


@pytest.mark.asyncio
async def test_model_timeout_falls_back_to_quoting_the_evidence():
    async def model(prompt):
        if "standalone" in prompt or '"grades"' in prompt:
            return "{}"
        raise TimeoutError

    state = await run(build_research_graph(Scripted([BAIL_HIT]), model), "droits du locataire bail commercial")
    assert state["status"] == "answered" and f"[{BAIL}]" in state["answer"]
    assert state["trace"][-3]["mode"] == "fallback" and state["trace"][-3]["error"] == "TimeoutError"


@pytest.mark.asyncio
async def test_budget_deadline_stops_corrective_loops():
    retriever = Scripted([NOISE_HIT])
    graph = build_research_graph(retriever)
    state = await graph.ainvoke({"question": "fiscalité des cryptomonnaies minées en orbite",
                                 "budget": Budget(max_attempts=5, max_retrievals=50, max_llm_calls=5, deadline_seconds=0.0)})
    assert state["status"] == "abstained" and len(retriever.calls) == 1


@pytest.mark.asyncio
async def test_graded_retriever_returns_relevant_first_and_drops_noise():
    retriever = GradedRetriever(Scripted([NOISE_HIT, BAIL_HIT]))
    hits = await retriever.search("droits du locataire bail commercial renouvellement", top_k=5)
    assert [h.chunk_id for h in hits] == [BAIL]
