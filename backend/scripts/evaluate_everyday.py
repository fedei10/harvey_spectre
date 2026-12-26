"""Rank of the expected law for everyday questions, with each new search feature on and off.

    PYTHONPATH=. venv/bin/python scripts/evaluate_everyday.py [index]
"""
import asyncio
import json
import sys
from pathlib import Path

from app.ai_engineering.legal_rag.lexical import STATUTES, LexicalConfig, law_number_variants
from app.ai_engineering.legal_rag.retrieval import LexicalLegalRetriever
from app.core.data_config import ElasticsearchSettings
from app.infrastructure.elasticsearch.client import create_elasticsearch_client

QUESTIONS = Path("evaluation/retrieval/real/everyday_holdout.jsonl")
CONFIGS = {
    "neither": LexicalConfig(everyday=False, prefer_statutes=False),
    "statutes": LexicalConfig(everyday=False),
    "everyday": LexicalConfig(prefer_statutes=False),
    "both": LexicalConfig(),
}


async def main(index: str, path: Path = QUESTIONS) -> None:
    client = create_elasticsearch_client()
    rows = [json.loads(line) for line in path.open()]
    try:
        for row in rows:  # a target missing from the corpus is a data gap, not a ranking miss
            number = row["law_number"]
            full = number if len(number.split("-")[0]) == 4 else f"19{number}"
            row["numbers"] = law_number_variants(full)
            found = await client.search(index=index, size=1, source=["title"], query={"bool": {"filter": [
                {"terms": {"law_number": row["numbers"]}}, {"terms": {"document_type": list(STATUTES)}}]}})
            hits = found["hits"]["hits"]
            row["title"] = hits[0]["_source"].get("title", "?") if hits else None
            print(row["id"], number, (row["title"] or "NOT INDEXED")[:110])
        rows = [row for row in rows if row["title"]]
        for name, config in CONFIGS.items():
            retriever = LexicalLegalRetriever(client, index, config)
            results = await asyncio.gather(*(retriever.search(row["query"], 5) for row in rows))
            ranks = [next((i for i, hit in enumerate(hits, 1) if hit.law_number in row["numbers"]
                           and hit.document_type in STATUTES), 0) for row, hits in zip(rows, results)]
            print(f"{name:9} first {ranks.count(1)}/{len(rows)}  top5 {sum(r > 0 for r in ranks)}/{len(rows)}  "
                  f"missed {[row['id'] for row, r in zip(rows, ranks) if not r]}")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else ElasticsearchSettings().ELASTICSEARCH_INDEX))
