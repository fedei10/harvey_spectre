"""Evaluate the chat agent (the graph the API serves) with Ragas.

  venv/bin/python scripts/evaluate_agent.py --model gemini-3.5-flash
  venv/bin/python scripts/evaluate_agent.py --ids E2E-KI-f2f2eb041a --limit 5

Runs each case of evaluation/end_to_end/cases.jsonl through the real agent,
its tools and Elasticsearch, then writes evaluation/agent/runs/<time>.json:
per case the tool calls, retrieved ids, answer, the judge-free checks
(evidence retrieved and cited, invented citations, repeated or failed tool
calls) and the Ragas scores (faithfulness, context relevance), plus a summary.

Pin --model: the default routes every call to a different model, so two runs
would not compare. Keep --judge the same between runs for the same reason.
With LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env every run is also
traced in LangSmith, tagged "evaluation".
"""
import argparse
import asyncio
import json
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from openai import AsyncOpenAI
from ragas.llms import llm_factory
from ragas.metrics.collections import ContextRelevance, Faithfulness

from app.ai_engineering.agent.graph import build_graph
from app.ai_engineering.agent.research import GradedRetriever
from app.ai_engineering.agent.tools.registry import create_chat_tools
from app.ai_engineering.legal_rag.evaluation.agent_eval import CITATION_ID, parse_run, summarize
from app.ai_engineering.legal_rag.evaluation.end_to_end import EndToEndCase
from app.ai_engineering.legal_rag.retrieval import BM25LegalRetriever, LexicalLegalRetriever
from app.core.config import settings
from app.core.data_config import BASE_DIR, ElasticsearchSettings
from app.infrastructure.elasticsearch.client import create_elasticsearch_client

CASES = BASE_DIR / "evaluation/end_to_end/cases.jsonl"


async def score(name, metric, row, **inputs):
    try:
        row["scores"][name] = round(float((await metric.ascore(**inputs)).value), 4)
    except Exception as exc:  # a judge failure must not lose the agent's run
        row["scores"][name] = None
        row.setdefault("judge_errors", []).append(f"{name}: {type(exc).__name__}: {str(exc)[:200]}")


async def evaluate(args) -> Path:
    cases = [EndToEndCase.model_validate_json(line) for line in CASES.open() if line.strip()]
    if args.ids:
        cases = [c for c in cases if c.id in args.ids]
    cases = cases[: args.limit or None]

    es_settings = ElasticsearchSettings()
    index = es_settings.ELASTICSEARCH_INDEX
    client = create_elasticsearch_client()
    # The retriever choices that change results, as in app.main's lifespan.
    retriever_class = LexicalLegalRetriever if es_settings.LEGAL_RETRIEVER == "lexical" else BM25LegalRetriever
    retriever = retriever_class(client=client, index_name=index)
    if es_settings.LEGAL_RESEARCH_GRADING:
        retriever = GradedRetriever(retriever)
    graph = build_graph(InMemorySaver(), tools=create_chat_tools(client, index, retriever))

    judge = llm_factory(args.judge, client=AsyncOpenAI(
        base_url=settings.FREELLMAPI_BASE_URL,
        api_key=settings.FREELLMAPI_API_KEY.get_secret_value(),
        timeout=120, max_retries=4,
    ))
    faithfulness, context_relevance = Faithfulness(llm=judge), ContextRelevance(llm=judge)

    rows = []
    try:
        for n, case in enumerate(cases, 1):
            row = {"id": case.id, "question": case.question, "expected_status": case.expected_status, "scores": {}}
            rows.append(row)
            started = time.perf_counter()
            try:
                state = await graph.ainvoke(
                    {"messages": [HumanMessage(content=case.question)], "model": args.model},
                    {"configurable": {"thread_id": f"eval-{case.id}-{uuid4()}"},
                     "run_name": f"eval {case.id}", "tags": ["evaluation"],
                     "metadata": {"case_id": case.id, "agent_model": args.model}},
                )
            except Exception as exc:
                row["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
                print(f"[{n}/{len(cases)}] {case.id} AGENT ERROR {row['error']}", flush=True)
                continue
            run = parse_run(case.question, state["messages"])
            row.update(
                latency_s=round(time.perf_counter() - started, 1),
                answer=run.answer,
                tool_calls=[asdict(c) for c in run.tool_calls],
                retrieved_ids=run.retrieved_ids,
                checks=run.checks(case.expected_citations),
            )
            if run.answer.strip() and run.contexts:
                # Ids are for the reader; the judge checks the claims around them.
                answer = CITATION_ID.sub("", run.answer)
                await score("faithfulness", faithfulness, row, user_input=case.question,
                            response=answer, retrieved_contexts=run.contexts)
                await score("context_relevance", context_relevance, row,
                            user_input=case.question, retrieved_contexts=run.contexts)
            c = row["checks"]
            print(f"[{n}/{len(cases)}] {case.id} {row['latency_s']}s tools={c['tools']} "
                  f"retrieved={c['evidence_retrieved']} cited={c['evidence_cited']} "
                  f"invented={len(c['invented_citations'])} scores={row['scores']}", flush=True)
    finally:
        await client.close()

    report = {
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "agent_model": args.model or settings.FREELLMAPI_MODEL_NAME,
        "judge": args.judge,
        "summary": summarize(rows),
        "cases": rows,
    }
    out = args.out / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report["summary"], indent=2))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", help="agent model (FreeLLMAPI id); default: FREELLMAPI_MODEL_NAME")
    parser.add_argument("--judge", default="gemini-3-flash-preview", help="judge model; keep it fixed between runs")
    parser.add_argument("--ids", nargs="*", help="only these case ids")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--out", type=Path, default=BASE_DIR / "evaluation/agent/runs")
    print("report:", asyncio.run(evaluate(parser.parse_args())))


if __name__ == "__main__":
    main()
