"""Lexical retrieval experiments (L13 BM25 tuning, L14 ablation).

    # Which Phase III feature earns its place? One run per switched-off feature.
    PYTHONPATH=. venv/bin/python scripts/lexical_experiments.py ablation --split dev

    # Grid-search BM25 k1/b. Closes and reopens --index for each point (a few
    # seconds of unavailability each), then restores the original similarity.
    PYTHONPATH=. venv/bin/python scripts/lexical_experiments.py tune-bm25 --index tunisian_legal_chunks_v1 --split dev

Questions default to the manual set plus the known-item set; tune on `dev`,
report on `test`.
"""
import argparse
import asyncio
import itertools
import json
from datetime import datetime, timezone
from pathlib import Path

from app.core.data_config import ElasticsearchSettings
from app.infrastructure.elasticsearch.client import create_elasticsearch_client
from app.ai_engineering.legal_rag.evaluation.evaluator import evaluate_retriever, load_qrels, load_questions
from app.ai_engineering.legal_rag.lexical import LexicalConfig
from app.ai_engineering.legal_rag.retrieval import BM25LegalRetriever, LexicalLegalRetriever

EVALUATION = Path("evaluation/retrieval")
QUESTION_SETS = [
    (EVALUATION / "questions.jsonl", EVALUATION / "qrels_v2.jsonl"),
    (EVALUATION / "known_items/questions.jsonl", EVALUATION / "known_items/qrels.jsonl"),
]


def load_sets(split: str | None):
    questions, qrels = [], {}
    for questions_path, qrels_path in QUESTION_SETS:
        if not questions_path.exists():
            continue
        loaded = load_questions(questions_path)
        judgments = load_qrels(qrels_path)
        for question in loaded:
            if split and (question.split or "dev") != split:
                continue
            questions.append(question)
            if question.id in judgments:
                qrels[question.id] = judgments[question.id]
    return questions, qrels


def summary(report: dict) -> dict:
    a, p = report["aggregate"], report["aggregate_parent"]
    return {
        "ndcg": round(a["ndcg"] or 0, 4), "mrr": round(a["reciprocal_rank"], 4), "hit": round(a["hit"], 4),
        "act_ndcg": round(p["ndcg"] or 0, 4), "p95_ms": round(a["latency_ms"]["p95"], 1),
        "by_category": {c: round(v["ndcg"] or 0, 4) for c, v in report["by_category"].items()},
    }


async def ablation(index: str, split: str | None, k: int, out: Path) -> dict:
    questions, qrels = load_sets(split)
    client = create_elasticsearch_client()
    results = {}
    try:
        variants = {"bm25_baseline": BM25LegalRetriever(client, index)}
        variants |= {name: LexicalLegalRetriever(client, index, config) for name, config in LexicalConfig.ablations().items()}
        for name, retriever in variants.items():
            report = await evaluate_retriever(retriever, questions, qrels, k=k, warmup=3)
            results[name] = summary(report)
            save(out, f"ablation_{name}", report)
            print(f"{name:<26} {json.dumps({x: y for x, y in results[name].items() if x != 'by_category'})}")
    finally:
        await client.close()
    return results


async def tune_bm25(index: str, split: str | None, k: int, out: Path) -> dict:
    questions, qrels = load_sets(split)
    client = create_elasticsearch_client()
    settings = await client.indices.get_settings(index=index)
    concrete = next(iter(settings))
    original = settings[concrete]["settings"]["index"].get("similarity", {}).get("default")
    results = {}

    async def set_similarity(value: dict | None) -> None:
        await client.indices.close(index=concrete)
        try:
            await client.indices.put_settings(index=concrete, settings={"index": {"similarity": {"default": value}}})
        finally:
            await client.indices.open(index=concrete, wait_for_active_shards=1)
        await client.cluster.health(index=concrete, wait_for_status="yellow", timeout="60s")

    try:
        for k1, b in itertools.product((0.8, 1.2, 1.6, 2.0), (0.3, 0.5, 0.75, 0.9)):
            await set_similarity({"type": "BM25", "k1": k1, "b": b})
            report = await evaluate_retriever(LexicalLegalRetriever(client, index), questions, qrels, k=k)
            results[f"k1={k1},b={b}"] = summary(report)
            print(f"k1={k1:<4} b={b:<5} {json.dumps({x: y for x, y in results[f'k1={k1},b={b}'].items() if x != 'by_category'})}")
    finally:
        # Back to what the index had (ES default BM25 k1=1.2, b=0.75 when unset).
        await set_similarity(original or {"type": "BM25", "k1": 1.2, "b": 0.75})
        await client.close()
    best = max(results, key=lambda key: results[key]["ndcg"])
    save(out, "bm25_grid", {"results": results, "best": best})
    return {"best": best, **results[best]}


def save(out: Path, name: str, payload: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (out / f"{name}_{stamp}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("ablation", "tune-bm25"))
    parser.add_argument("--index", default=ElasticsearchSettings().ELASTICSEARCH_INDEX)
    parser.add_argument("--split", choices=("dev", "test"))
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--out", type=Path, default=EVALUATION / "runs")
    args = parser.parse_args()
    run = ablation if args.command == "ablation" else tune_bm25
    print(json.dumps(asyncio.run(run(args.index, args.split, args.k, args.out)), indent=2))


if __name__ == "__main__":
    main()
