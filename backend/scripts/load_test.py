"""Retrieval load test (roadmap Phase XI): concurrent searches straight
against Elasticsearch, no auth or LLM in the way.

    PYTHONPATH=. venv/bin/python scripts/load_test.py --concurrency 1,8,32 --requests 200
"""
import argparse
import asyncio
import json
import random
import time
from pathlib import Path

from app.core.data_config import ElasticsearchSettings
from app.infrastructure.elasticsearch.client import create_elasticsearch_client
from app.ai_engineering.legal_rag.retrieval import BM25LegalRetriever, LexicalLegalRetriever


async def level(retriever, queries: list[str], concurrency: int, total: int) -> dict:
    semaphore = asyncio.Semaphore(concurrency)
    latencies, errors = [], 0

    async def one(query: str) -> None:
        nonlocal errors
        async with semaphore:
            started = time.perf_counter()
            try:
                await retriever.search(query, top_k=5)
                latencies.append((time.perf_counter() - started) * 1000)
            except Exception:
                errors += 1

    started = time.perf_counter()
    await asyncio.gather(*(one(random.choice(queries)) for _ in range(total)))
    elapsed = time.perf_counter() - started
    latencies.sort()
    pick = lambda p: round(latencies[min(len(latencies) - 1, int(p * len(latencies)))], 1) if latencies else None
    return {"concurrency": concurrency, "requests": total, "errors": errors, "throughput_rps": round(total / elapsed, 1),
            "p50_ms": pick(0.5), "p95_ms": pick(0.95), "p99_ms": pick(0.99)}


async def main(args) -> list[dict]:
    queries = [json.loads(line)["query"] for line in Path(args.questions).read_text().splitlines() if line.strip()]
    client = create_elasticsearch_client()
    index = ElasticsearchSettings().ELASTICSEARCH_INDEX
    retriever = LexicalLegalRetriever(client, index) if args.retriever == "lexical" else BM25LegalRetriever(client, index)
    try:
        return [await level(retriever, queries, c, args.requests) for c in map(int, args.concurrency.split(","))]
    finally:
        await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--questions", default="evaluation/retrieval/known_items/questions.jsonl")
    parser.add_argument("--retriever", choices=("lexical", "bm25"), default="lexical")
    parser.add_argument("--concurrency", default="1,8,32")
    parser.add_argument("--requests", type=int, default=200)
    for row in asyncio.run(main(parser.parse_args())):
        print(json.dumps(row))
