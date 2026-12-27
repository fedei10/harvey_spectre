"""Lexical, dense, hybrid and reranked search on the same questions.

    PYTHONPATH=. venv/bin/python scripts/evaluate_hybrid.py models --models e5-small,bge-m3
    PYTHONPATH=. venv/bin/python scripts/evaluate_hybrid.py pipelines --split test

`models` ranks every law passage exactly (no index), to choose an embedder.
`pipelines` runs the real retrievers against Elasticsearch and scripts/serve_models.py.

Everyday questions are labelled with the law that governs them, so a hit means
"the right law", not "the right article", and not "in force". The known-item set
is labelled with the exact passage. Tune on `dev`; `test` is for the final report.
"""
import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.ai_engineering.legal_rag.lexical import STATUTES, law_number_variants
from app.ai_engineering.legal_rag.retrieval import (
    ArabicEditionRetriever, ArabicGapDense, DenseLegalRetriever, HybridLegalRetriever, LexicalLegalRetriever, RerankingRetriever,
)
from app.core.data_config import ElasticsearchSettings
from app.infrastructure.elasticsearch.client import create_elasticsearch_client
from app.infrastructure.model_server import RemoteModels

DATA = Path("evaluation/retrieval")
LAW_FILTER = [{"terms": {"document_type": list(STATUTES)}}]


def spellings(number: str) -> set[str]:
    year, serial = number.split("-")
    return set(law_number_variants(f"{year if len(year) == 4 else '19' + year}-{serial}"))


def questions(split: str) -> dict[str, list[dict]]:
    # "final": Arabic questions frozen before the Arabic index was first searched.
    source = "real/arabic_test.jsonl" if split == "final" else "real/law_level.jsonl"
    rows = [json.loads(line) for line in (DATA / source).open()]
    groups = {f"everyday_{lang}": [r | {"laws": set().union(*map(spellings, r["law_numbers"]))}
                                   for r in rows if r["split"] == split and r["language"] == lang] for lang in ("fr", "ar")}
    known = [json.loads(line) for line in (DATA / "known_items/questions.jsonl").open()]
    groups["references"] = [r for r in known if r["split"] == split]
    return {name: group for name, group in groups.items() if group}


def relevant(question: dict, hit) -> bool:
    if "laws" in question:
        return hit.law_number in question["laws"] and hit.document_type in STATUTES
    return hit.chunk_id == question["expected_evidence"]


def summarize(flags: list[list[bool]], seconds: list[float]) -> dict:
    ranks = [next((i for i, ok in enumerate(row, 1) if ok), 0) for row in flags]
    n = len(ranks)
    ms = np.array(seconds) * 1000
    return {
        "n": n, "hit@1": round(sum(r == 1 for r in ranks) / n, 3), "hit@5": round(sum(0 < r <= 5 for r in ranks) / n, 3),
        "hit@10": round(sum(r > 0 for r in ranks) / n, 3), "mrr@10": round(sum(1 / r for r in ranks if r) / n, 3),
        "precision@5": round(sum(sum(row[:5]) for row in flags) / (5 * n), 3),
        "p50_ms": round(float(np.percentile(ms, 50)), 1), "p95_ms": round(float(np.percentile(ms, 95)), 1),
    }


async def pipelines(split: str, index: str, vectors: str, only: list[str] | None) -> dict:
    client = create_elasticsearch_client().options(request_timeout=30)
    models = RemoteModels(ElasticsearchSettings().MODEL_SERVER_URL, timeout=60)
    lexical, dense = LexicalLegalRetriever(client, index), DenseLegalRetriever(client, vectors, models)
    hybrid = HybridLegalRetriever(lexical, dense)

    class LawsOnly:
        """The lexical half also limited to laws: what a legal metadata filter is worth."""
        async def search(self, query, top_k=5):
            return await lexical.search(query, top_k=top_k, filters=LAW_FILTER)

    arabic_index = ElasticsearchSettings().LEGAL_ARABIC_INDEX
    arabic = DenseLegalRetriever(client, arabic_index, models)
    gaps = ArabicGapDense(dense, arabic)

    configs = {
        "arabic_only": arabic,
        "arabic": ArabicEditionRetriever(HybridLegalRetriever(lexical, gaps), gaps, client, arabic_index),
        "lexical": lexical, "dense": dense, "hybrid": hybrid,
        **{f"hybrid_{w}": HybridLegalRetriever(lexical, dense, weights=(w, 1 - w)) for w in (0.5, 0.4, 0.2, 0.1)},
        "hybrid_laws": HybridLegalRetriever(LawsOnly(), dense),
        "hybrid_rerank": RerankingRetriever(hybrid, models, depth=30),
        "hybrid_rerank_10": RerankingRetriever(hybrid, models, depth=10),
        "hybrid_laws_rerank": RerankingRetriever(HybridLegalRetriever(LawsOnly(), dense), models, depth=30),
    }
    report, details = {}, {}
    try:
        if only != ["lexical"]:
            await dense.search("mise en route")
        for name, retriever in configs.items():
            if only and name not in only:
                continue
            for group, rows in questions(split).items():
                if name == "dense" and group == "references":
                    continue
                flags, seconds = [], []
                for row in rows:
                    started = time.perf_counter()
                    hits = await retriever.search(row["query"], top_k=10)
                    seconds.append(time.perf_counter() - started)
                    flags.append([relevant(row, hit) for hit in hits])
                    details.setdefault(row["id"], {})[name] = next((i for i, ok in enumerate(flags[-1], 1) if ok), 0)
                report.setdefault(group, {})[name] = summarize(flags, seconds)
                print(f"{group:12} {name:20}", report[group][name], flush=True)
    finally:
        await client.close()
    return {"split": split, "index": index, "vectors": vectors, "report": report, "ranks": details}


async def compare_models(names: list[str], split: str, device: str, batch: int, index: str) -> dict:
    from scripts.dense_tools import embedder_for, law_passages, passage_text

    client = create_elasticsearch_client().options(request_timeout=120)
    passages = [s for page in [p async for p in law_passages(client, index, 5000)] for s in page]
    await client.close()
    texts, results = [passage_text(s) for s in passages], {}
    for name in names:
        embedder = embedder_for(name, device, batch)
        started = time.perf_counter()
        matrix = np.vstack([embedder.embed_documents(texts[i:i + 1000]) for i in range(0, len(texts), 1000)])
        elapsed = time.perf_counter() - started
        entry = {"dimensions": matrix.shape[1], "index_seconds": round(elapsed), "raw_vectors_mb": round(matrix.nbytes / 1e6)}
        for group, rows in questions(split).items():
            if group == "references":
                continue
            flags, seconds = [], []
            for row in rows:
                started = time.perf_counter()
                vector = embedder.embed_query(row["query"])
                seconds.append(time.perf_counter() - started)
                top, acts = [], {}
                for i in np.argsort(-(matrix @ vector))[:200]:  # two passages per act, like the live search
                    parent = passages[i]["parent_id"]
                    acts[parent] = acts.get(parent, 0) + 1
                    if acts[parent] <= 2:
                        top.append(passages[i])
                flags.append([s.get("law_number") in row["laws"] for s in top[:10]])
            entry[group] = summarize(flags, seconds)
        results[name] = entry
        print(name, json.dumps(entry), flush=True)
        del embedder
    return {"split": split, "passages": len(texts), "models": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("models", "pipelines"))
    parser.add_argument("--split", choices=("dev", "test", "final"), default="dev")
    parser.add_argument("--models", default="e5-small,bge-m3")
    parser.add_argument("--only", help="comma-separated pipeline names")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--index", default=ElasticsearchSettings().ELASTICSEARCH_INDEX)
    parser.add_argument("--vectors", default=ElasticsearchSettings().LEGAL_VECTOR_INDEX)
    args = parser.parse_args()
    if args.command == "models":
        result = asyncio.run(compare_models(args.models.split(","), args.split, args.device, args.batch, args.index))
    else:
        result = asyncio.run(pipelines(args.split, args.index, args.vectors, args.only and args.only.split(",")))
    out = DATA / f"runs/hybrid-{args.command}-{args.split}-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print(out)
