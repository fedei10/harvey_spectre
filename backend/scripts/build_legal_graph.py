"""Build the legal knowledge graph (roadmap J01–J13) from the corpus.

    PYTHONPATH=. venv/bin/python scripts/build_legal_graph.py --out ../dataset2/legal_graph
    PYTHONPATH=. venv/bin/python scripts/build_legal_graph.py --out ../dataset2/legal_graph --load

Writes instruments.jsonl, relations.jsonl and conflicts.jsonl (J12 review
queue). `--load` also upserts into Postgres (DATABASE_URL or POSTGRES_*).
"""
import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

from app.core.data_config import DatasetSettings
from app.repositories.legal_segments import iter_legal_segments
from app.ai_engineering.legal_rag.legal_graph import build_graph


def write(path: Path, rows) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


async def load(graph) -> None:
    from psycopg_pool import AsyncConnectionPool
    from app.infrastructure.postgres.legal_graph import LegalGraphStore
    from app.infrastructure.postgres.checkpoint import get_checkpoint_dsn  # same database as checkpoints

    async with AsyncConnectionPool(get_checkpoint_dsn(), open=False, kwargs={"autocommit": True}) as pool:
        store = LegalGraphStore(pool)
        await store.setup()
        await store.save(graph)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DatasetSettings().LEGAL_DATASET_PATH)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--load", action="store_true")
    args = parser.parse_args()

    segments = (s for s in iter_legal_segments(args.dataset, args.limit) if s.corpus == "journal-officiel")
    graph = build_graph(segments)
    args.out.mkdir(parents=True, exist_ok=True)
    write(args.out / "instruments.jsonl", (i.__dict__ for i in graph.instruments.values()))
    write(args.out / "relations.jsonl", (r.__dict__ for r in graph.relations))
    write(args.out / "conflicts.jsonl", graph.conflicts())
    if args.load:
        asyncio.run(load(graph))
    print(json.dumps({"instruments": len(graph.instruments),
                      "relations": dict(Counter(r.kind for r in graph.relations)),
                      "conflicts": len(graph.conflicts()), "loaded": args.load}, indent=2))


if __name__ == "__main__":
    main()
