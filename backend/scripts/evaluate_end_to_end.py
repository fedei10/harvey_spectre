"""End-to-end evaluation of the research graph (roadmap Phase X).

    PYTHONPATH=. venv/bin/python scripts/evaluate_end_to_end.py seed            # write starter cases
    PYTHONPATH=. venv/bin/python scripts/evaluate_end_to_end.py run --robustness
    PYTHONPATH=. venv/bin/python scripts/evaluate_end_to_end.py run --no-llm   # retrieval + extractive answers only

Needs Elasticsearch; the LLM is the configured FreeLLMAPI model unless --no-llm.
"""
import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from app.core.data_config import ElasticsearchSettings
from app.infrastructure.elasticsearch.client import create_elasticsearch_client
from app.ai_engineering.agent.research import build_research_graph
from app.ai_engineering.legal_rag.evaluation.end_to_end import EndToEndCase, consistency, perturb, score_run, summarize
from app.ai_engineering.legal_rag.retrieval import LexicalLegalRetriever

CASES = Path("evaluation/end_to_end/cases.jsonl")


def seed() -> dict:
    """Starter cases from the benchmark: reference questions with known
    evidence, the manual questions, and questions the corpus cannot answer."""
    cases = []
    known = [json.loads(line) for line in Path("evaluation/retrieval/known_items/questions.jsonl").read_text().splitlines()]
    for question in [q for q in known if q["split"] == "test"][:20]:
        cases.append(EndToEndCase(id=f"E2E-{question['id']}", question=question["query"],
                                  expected_citations=[question["expected_evidence"]]))
    manual = [json.loads(line) for line in Path("evaluation/retrieval/questions.jsonl").read_text().splitlines() if line.strip()]
    qrels = [json.loads(line) for line in Path("evaluation/retrieval/qrels_v2.jsonl").read_text().splitlines() if line.strip()]
    for question in manual:
        positives = [j["chunk_id"] for j in qrels if j["query_id"] == question["id"] and j["relevance"] == 2]
        cases.append(EndToEndCase(id=f"E2E-{question['id']}", question=question["query"], expected_citations=positives))
    for i, text in enumerate([
        "Quelle est la réglementation tunisienne sur les voitures volantes autonomes ?",
        "Quel est le taux de TVA applicable aux NFT sur la blockchain en 2030 ?",
        "Quelle loi tunisienne encadre le minage de cryptomonnaies sur la Lune ?",
    ]):
        cases.append(EndToEndCase(id=f"E2E-UNANSWERABLE-{i}", question=text, expected_status="abstained"))
    cases.append(EndToEndCase(id="E2E-GREETING", question="Bonjour !", expected_status="greeting"))
    cases.append(EndToEndCase(id="E2E-VAGUE", question="la loi ?", expected_status="clarify"))
    CASES.parent.mkdir(parents=True, exist_ok=True)
    CASES.write_text("".join(c.model_dump_json() + "\n" for c in cases))
    return {"cases": len(cases), "path": str(CASES),
            "note": "add must_mention facts and as_of/forbidden_instruments cases by hand"}


def generator():
    from langchain_openai import ChatOpenAI
    from app.core.config import settings

    model = ChatOpenAI(model=settings.FREELLMAPI_MODEL_NAME, base_url=settings.FREELLMAPI_BASE_URL,
                       api_key=settings.FREELLMAPI_API_KEY.get_secret_value(), temperature=0,
                       timeout=settings.FREELLMAPI_TIMEOUT, max_retries=1, use_responses_api=False)

    async def generate(prompt: str) -> str:
        return (await model.ainvoke(prompt)).text

    return generate


async def run(use_llm: bool, robustness: bool, out: Path) -> dict:
    cases = [EndToEndCase.model_validate_json(line) for line in CASES.read_text().splitlines() if line.strip()]
    client = create_elasticsearch_client()
    graph = build_research_graph(LexicalLegalRetriever(client, ElasticsearchSettings().ELASTICSEARCH_INDEX),
                                 generator() if use_llm else None)
    scores, robust = [], []
    try:
        for case in cases:
            started = time.perf_counter()
            try:
                state = await graph.ainvoke({"question": case.question})
            except Exception as error:  # one broken case must not lose the run
                state = {"status": f"error:{type(error).__name__}", "answer": ""}
            scores.append({**score_run(case, state, (time.perf_counter() - started) * 1000),
                           "question": case.question, "answer": state.get("answer", "")})
            print(f"{case.id:<28} {scores[-1]['status']:<10} grounded={scores[-1]['grounded']} "
                  f"citation_recall={scores[-1]['citation_recall']}", flush=True)
            if robustness and case.expected_status == "answered":
                for name, variant in perturb(case.question).items():
                    other = await graph.ainvoke({"question": variant})
                    robust.append({"id": case.id, "variant": name, "consistency": consistency(state, other)})
    finally:
        await client.close()
    report = {"summary": summarize(scores), "llm": use_llm, "scores": scores}
    if robust:
        report["robustness"] = {
            name: round(sum(r["consistency"] for r in robust if r["variant"] == name)
                        / max(1, sum(r["variant"] == name for r in robust)), 4)
            for name in {r["variant"] for r in robust}
        }
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"e2e_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return {"summary": report["summary"], "robustness": report.get("robustness"), "report": str(path)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("seed", "run"))
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--robustness", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("evaluation/end_to_end/runs"))
    args = parser.parse_args()
    result = seed() if args.command == "seed" else asyncio.run(run(not args.no_llm, args.robustness, args.out))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
