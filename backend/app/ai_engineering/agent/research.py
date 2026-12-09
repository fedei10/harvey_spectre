"""Agentic legal research graph (roadmap Phase VII, A01–A19).

    route ─┬─ greeting / clarify (A16 interrupt) ──────────────────────► END
           └─ retrieve ─► grade ─► decide ─┬─ sufficient ─► answer ─► verify ─┬─► END
                 ▲                         │                    ▲            └─ reflect (once)
                 └──── rewrite (A08) ◄─────┼─ budget left       └──────────────┘
                                           └─ exhausted ─► abstain (A19) ─► END

Separate from the chat graph on purpose: the chat graph's nodes, SSE events
and checkpoint keys stay as they are. The chat agent reaches this graph
through `search_legal_documents` (evidence-only mode, see `GradedRetriever`);
the evaluation harness runs it end to end.
"""
import asyncio
import operator
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.schemas.legal_search import LegalSearchHit
from app.ai_engineering.legal_rag.context import (
    PROMPTS, context_budget, expand_citations, pack_context, prompt_version,
)
from app.ai_engineering.legal_rag.evidence import abstention, grade_evidence, sufficient, verify_answer
from app.ai_engineering.legal_rag.lexical import analyze_query
from app.ai_engineering.legal_rag.query_intelligence import plan_query

Generate = Callable[[str], Awaitable[str]]


class Budget(TypedDict):
    """A14: hard ceilings per question."""
    max_attempts: int
    max_retrievals: int
    max_llm_calls: int
    deadline_seconds: float


DEFAULT_BUDGET = Budget(max_attempts=2, max_retrievals=12, max_llm_calls=6, deadline_seconds=45.0)


class ResearchState(TypedDict, total=False):
    """A01: everything a research run knows, checkpoint-serializable (plain data)."""
    question: str
    history: list[str]
    language: str
    evidence_only: bool
    allow_interrupt: bool
    budget: Budget
    route: str
    queries: list[str]
    hits: dict[str, list[dict]]
    grades: dict[str, list[dict]]
    missing: list[str]
    attempts: int
    retrievals: int
    llm_calls: int
    started_at: float
    answer: str
    verification: dict
    reflections: int
    web_tried: bool
    status: str
    trace: Annotated[list[dict], operator.add]   # A18


def _trace(node: str, started: float, **detail: Any) -> list[dict]:
    return [{"node": node, "ms": round((time.perf_counter() - started) * 1000, 1), **detail}]


async def with_retry(call: Callable[[], Awaitable[Any]], timeout: float, attempts: int = 2) -> Any:
    """A15: bounded retry with a per-call timeout; the last error propagates."""
    for attempt in range(attempts):
        try:
            return await asyncio.wait_for(call(), timeout)
        except (asyncio.TimeoutError, ConnectionError, OSError):
            if attempt == attempts - 1:
                raise
            await asyncio.sleep(0.2 * (attempt + 1))


def build_research_graph(
    retriever,
    generate: Generate | None = None,
    *,
    checkpointer=None,
    web_search: Callable[[str], Awaitable[list[LegalSearchHit]]] | None = None,
    top_k: int = 6,
    retrieval_timeout: float = 10.0,
    answer_prompt: str | None = None,
    legal_status: Callable[[list[str]], Awaitable[list[str]]] | None = None,
    context_window: int = 32_000,
    answer_timeout: float = 60.0,
):
    def over_budget(state: ResearchState, llm: bool = False) -> bool:
        budget = state.get("budget", DEFAULT_BUDGET)
        if time.perf_counter() - state.get("started_at", time.perf_counter()) > budget["deadline_seconds"]:
            return True
        if llm and state.get("llm_calls", 0) >= budget["max_llm_calls"]:
            return True
        return state.get("retrievals", 0) >= budget["max_retrievals"]

    async def route(state: ResearchState) -> dict:
        started = time.perf_counter()
        model = generate if generate and not over_budget(state, llm=True) else None
        plan = await plan_query(state["question"], state.get("history", []), model)
        update: dict[str, Any] = {
            "language": plan.language, "started_at": state.get("started_at") or time.perf_counter(),
            "llm_calls": state.get("llm_calls", 0) + (1 if model else 0),
        }
        if plan.intent == "greeting":
            return {**update, "route": "greeting", "status": "greeting", "trace": _trace("route", started, route="greeting")}
        if plan.needs_clarification:
            if state.get("allow_interrupt"):
                # A16: pause; `Command(resume=<answer>)` continues with the clarified question.
                answer = interrupt({"clarification": plan.needs_clarification})
                return {**update, "question": f"{state['question']} — {answer}", "route": "replan",
                        "trace": _trace("route", started, route="clarified")}
            return {**update, "route": "clarify", "status": "clarify", "answer": plan.needs_clarification,
                    "trace": _trace("route", started, route="clarify")}
        # A03/A04: one search for a reference, the plan's searches otherwise.
        queries = plan.searches[:1] if plan.intent == "exact_reference" else plan.searches
        return {**update, "route": "retrieve", "queries": queries or [state["question"]], "attempts": 0,
                "trace": _trace("route", started, route="retrieve", intent=plan.intent, queries=queries, notes=plan.notes)}

    async def retrieve(state: ResearchState) -> dict:
        started = time.perf_counter()
        queries = state["queries"]

        async def one(query: str) -> list[dict]:
            hits = await with_retry(lambda: retriever.search(query, top_k=top_k), retrieval_timeout)
            return [h.model_dump(mode="json") for h in hits]

        # A05: sub-questions in parallel; a failed one is empty, not fatal.
        results = await asyncio.gather(*(one(q) for q in queries), return_exceptions=True)
        hits = dict(state.get("hits", {}))
        errors = []
        for query, result in zip(queries, results):
            if isinstance(result, BaseException):
                errors.append(f"{query}: {type(result).__name__}")
                result = []
            hits[query] = result
        return {"hits": hits, "retrievals": state.get("retrievals", 0) + len(queries),
                "trace": _trace("retrieve", started, queries=queries, counts=[len(hits[q]) for q in queries], errors=errors)}

    async def grade(state: ResearchState) -> dict:
        started = time.perf_counter()
        grades = dict(state.get("grades", {}))
        model = generate if generate and not over_budget(state, llm=True) else None
        for query in state["queries"]:
            hits = [LegalSearchHit.model_validate(h) for h in state["hits"].get(query, [])]
            grades[query] = [asdict(g) for g in await grade_evidence(query, hits, model)]
        enough, missing = sufficient({q: [_grade(g) for g in grades[q]] for q in state["queries"]})
        return {"grades": grades, "missing": missing, "llm_calls": state.get("llm_calls", 0) + (1 if model else 0),
                "trace": _trace("grade", started, sufficient=enough, missing=missing)}

    def decide(state: ResearchState) -> str:
        if not state.get("missing"):
            return "evidence" if state.get("evidence_only") else "answer"
        budget = state.get("budget", DEFAULT_BUDGET)
        if state.get("attempts", 0) < budget["max_attempts"] and not over_budget(state):
            return "rewrite"  # A07/A13: corrective loop, bounded
        if web_search and not state.get("evidence_only") and not state.get("web_tried"):
            return "web"
        return "evidence" if state.get("evidence_only") else "abstain"

    async def rewrite(state: ResearchState) -> dict:
        """A08: rewrite only the sub-questions that found nothing relevant."""
        started = time.perf_counter()
        rewritten = []
        for query in state["missing"]:
            analysis = analyze_query(query)
            words = [w for w in analysis.text.split() if len(w) > 3]
            candidate = " ".join([*analysis.expansions, *words]) or query
            if generate and not over_budget(state, llm=True):
                try:
                    candidate = (await asyncio.wait_for(generate(
                        "Reformule cette recherche pour un moteur plein texte sur le Journal officiel tunisien, "
                        f"en mots-clés juridiques français, sans phrase : {query}"), 8.0)).strip().splitlines()[0] or candidate
                except (asyncio.TimeoutError, ValueError, IndexError):
                    pass
            rewritten.append(candidate if candidate != query else f"{query} texte réglementaire")
        return {"queries": rewritten, "attempts": state.get("attempts", 0) + 1,
                "llm_calls": state.get("llm_calls", 0) + (len(rewritten) if generate else 0),
                "trace": _trace("rewrite", started, queries=rewritten)}

    async def web(state: ResearchState) -> dict:
        """CRAG's external correction. Results are context, never authority."""
        started = time.perf_counter()
        found = await web_search(state["question"])
        hits = dict(state.get("hits", {}))
        hits["web:" + state["question"]] = [h.model_dump(mode="json") for h in found]
        grades = dict(state.get("grades", {}))
        grades["web:" + state["question"]] = [
            {"chunk_id": h.chunk_id, "label": "partial", "score": 0.5, "reason": "web, non-authoritative"} for h in found
        ]
        return {"hits": hits, "grades": grades, "missing": [] if found else state["missing"], "web_tried": True,
                "trace": _trace("web", started, results=len(found))}

    def evidence_hits(state: ResearchState) -> list[LegalSearchHit]:
        ranked: dict[str, tuple[float, LegalSearchHit]] = {}
        for query, grades in state.get("grades", {}).items():
            by_id = {h["chunk_id"]: h for h in state["hits"].get(query, [])}
            for rank, g in enumerate(grades):
                if g["label"] == "irrelevant" or g["chunk_id"] not in by_id:
                    continue
                value = (2.0 if g["label"] == "relevant" else 1.0) - rank * 0.01
                if g["chunk_id"] not in ranked or ranked[g["chunk_id"]][0] < value:
                    ranked[g["chunk_id"]] = (value, LegalSearchHit.model_validate(by_id[g["chunk_id"]]))
        return [hit for _, hit in sorted(ranked.values(), key=lambda item: -item[0])][: top_k * 2]

    async def evidence(state: ResearchState) -> dict:
        return {"status": "evidence", "trace": _trace("evidence", time.perf_counter(), count=len(evidence_hits(state)))}

    async def answer(state: ResearchState, feedback: str = "") -> dict:
        started = time.perf_counter()
        hits = evidence_hits(state)

        def extractive(mode: str) -> dict:
            # Deterministic fallback: quote the best passages with their citations.
            text = "\n".join(f"- {h.original_text[:400].strip()} [{h.chunk_id}]" for h in hits[:3])
            return {"answer": text, "trace": _trace("answer", started, mode=mode)}

        if generate is None or over_budget(state, llm=True):
            return extractive("extractive")
        # Phase IX: token budget, compression, ordering, short citation labels.
        budget = context_budget(context_window, PROMPTS[PROMPT_NAME], 0)
        pack = pack_context(hits, state["question"], budget)
        prompt = (answer_prompt or PROMPTS[PROMPT_NAME]).format(
            question=state["question"], context=pack.text, feedback=feedback or "aucune",
            language="arabe" if state.get("language") == "ar" else "français",
        )
        try:
            text = await asyncio.wait_for(generate(prompt), answer_timeout)
        except Exception as error:  # A15: a provider outage degrades to quoting, never to a crash
            fallback = extractive("fallback")
            fallback["trace"][0]["error"] = type(error).__name__
            if state.get("answer"):
                fallback["answer"] = state["answer"]  # keep the draft being reflected on
            return {**fallback, "llm_calls": state.get("llm_calls", 0) + 1}
        return {"answer": expand_citations(text.strip(), pack.citations), "llm_calls": state.get("llm_calls", 0) + 1,
                "trace": _trace("answer", started, mode="generated", evidence=len(hits), context_tokens=pack.tokens,
                                dropped=pack.dropped, prompt=prompt_version(PROMPT_NAME))}

    async def verify(state: ResearchState) -> dict:
        started = time.perf_counter()
        result = verify_answer(state["question"], state.get("answer", ""), evidence_hits(state))
        return {"verification": {**asdict(result), "grounded": result.grounded, "feedback": result.feedback()},
                "trace": _trace("verify", started, grounded=result.grounded, relevance=result.relevance)}

    def after_verify(state: ResearchState) -> str:
        verification = state["verification"]
        ok = verification["grounded"] and (verification["relevance"] >= 0.3 or verification["abstained"])
        if ok or state.get("reflections", 0) >= 1 or generate is None:
            return "finish"
        return "reflect"

    async def reflect(state: ResearchState) -> dict:
        """A12: one regeneration with the verifier's findings."""
        update = await answer(state, feedback=state["verification"]["feedback"])
        update["reflections"] = state.get("reflections", 0) + 1
        update["trace"] = [{**update["trace"][0], "node": "reflect"}]
        return update

    async def finish(state: ResearchState) -> dict:
        verification = state.get("verification", {})
        text = state.get("answer", "")
        if verification and not verification.get("grounded"):
            # J16: say so rather than silently ship an unverified claim.
            note = ("\n\n⚠️ Certaines affirmations n'ont pas pu être rattachées à une source citée ; "
                    "vérifiez-les dans les textes avant de vous y fier.")
            text += note
        notes = []
        if legal_status:
            # J09/J16: tell the reader when a cited text was amended or repealed since.
            cited = [h for h in evidence_hits(state) if h.chunk_id in set(verification.get("cited", []))]
            notes = await legal_status(instrument_ids(cited))
            if notes:
                text += "\n\nÉtat des textes cités : " + " ".join(notes)
        return {"answer": text, "status": "answered", "trace": _trace("finish", time.perf_counter(), legal_notes=notes)}

    async def abstain(state: ResearchState) -> dict:
        return {"answer": abstention(state.get("language", "fr"), state.get("missing", [])), "status": "abstained",
                "trace": _trace("abstain", time.perf_counter(), missing=state.get("missing", []))}

    builder = StateGraph(ResearchState)
    for name, node in (("route", route), ("retrieve", retrieve), ("grade", grade), ("rewrite", rewrite),
                       ("web", web), ("evidence", evidence), ("answer", answer), ("verify", verify),
                       ("reflect", reflect), ("finish", finish), ("abstain", abstain)):
        builder.add_node(name, node)
    builder.add_edge(START, "route")
    builder.add_conditional_edges("route", lambda s: {"retrieve": "retrieve", "replan": "route"}.get(s["route"], END))
    builder.add_edge("retrieve", "grade")
    builder.add_conditional_edges("grade", decide, ["answer", "rewrite", "web", "evidence", "abstain"])
    builder.add_edge("rewrite", "retrieve")
    builder.add_conditional_edges("web", lambda s: "abstain" if s.get("missing") else "answer", ["answer", "abstain"])
    builder.add_edge("answer", "verify")
    builder.add_conditional_edges("verify", after_verify, ["reflect", "finish"])
    builder.add_edge("reflect", "verify")
    builder.add_edge("evidence", END)
    builder.add_edge("finish", END)
    builder.add_edge("abstain", END)
    graph = builder.compile(checkpointer=checkpointer)
    graph.evidence_hits = evidence_hits  # used by GradedRetriever
    return graph


def instrument_ids(hits: list[LegalSearchHit]) -> list[str]:
    """Hits carry `document_type` + `law_number`; the graph keys on canonical ids."""
    from app.ai_engineering.legal_rag.corpus.references import find_instruments
    from app.ai_engineering.legal_rag.legal_graph import instrument_id

    ids = []
    for hit in hits:
        if hit.law_number and hit.document_type:
            found = find_instruments(f"{hit.document_type.replace('_', ' ')} n° {hit.law_number}")
            ids += [instrument_id(found[0])] if found else []
    return list(dict.fromkeys(ids))


def _grade(data: dict):
    from app.ai_engineering.legal_rag.evidence import Grade
    return Grade(**data)


PROMPT_NAME = "answer/v2"


class GradedRetriever:
    """The research graph in evidence-only mode, behind the retriever interface
    `search_legal_documents` already uses: same tool, graded and corrected hits."""

    def __init__(self, retriever, generate: Generate | None = None, budget: Budget | None = None):
        self.graph = build_research_graph(retriever, generate)
        self.budget = budget or Budget(max_attempts=1, max_retrievals=6, max_llm_calls=2, deadline_seconds=20.0)

    async def search(self, query: str, top_k: int = 5) -> list[LegalSearchHit]:
        state = await self.graph.ainvoke({"question": query, "evidence_only": True, "budget": self.budget})
        return self.graph.evidence_hits(state)[:top_k]
