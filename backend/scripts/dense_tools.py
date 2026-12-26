"""Dense retrieval tooling (roadmap V01, V06, V07, V13, V14).

  add-mapping   add the `embedding` dense_vector field to an index (new fields only)
  build-index   copy the laws of --index into the vector index --out, with their vectors;
                resumable and incremental (vectors are cached, current passages skipped)
  embed         resumable: embeds indexed legal chunks that lack this model's vector
  benchmark     compare embedding models on the benchmark's candidate pool, offline of kNN
  benchmark-rerankers  compare cross-encoders reranking the lexical top-N (quality + latency)
  export-pairs  (query, positive, hard negative) triples for fine-tuning
  train         fine-tune a sentence-transformers model on exported pairs (GPU advised)

    PYTHONPATH=. venv/bin/python scripts/dense_tools.py benchmark --models e5-small,bge-m3 --device cpu
    PYTHONPATH=. venv/bin/python scripts/dense_tools.py add-mapping --model e5-small
    PYTHONPATH=. venv/bin/python scripts/dense_tools.py embed --model e5-small --device cuda --limit 20000

Models need `pip install -r requirements-ml.txt`. Vectors are cached in
dataset2/.embeddings/<model>.sqlite, so an interrupted job resumes for free.
"""
import argparse
import asyncio
import json
import time
from pathlib import Path

import numpy as np
from elasticsearch.helpers import async_bulk

from app.core.data_config import DatasetSettings, ElasticsearchSettings
from app.infrastructure.elasticsearch.client import create_elasticsearch_client
from app.infrastructure.embeddings import PRESETS, create_embedder
from app.ai_engineering.legal_rag.dense import LEGAL_FILTER, embedding_text, vector_mapping
from app.ai_engineering.legal_rag.lexical import STATUTES
from app.infrastructure.elasticsearch.search import SOURCE_FIELDS
from app.ai_engineering.legal_rag.evaluation_metrics import evaluate_ranking

CACHE_DIR = DatasetSettings().EMBEDDING_CACHE_DIR or DatasetSettings().LEGAL_DATASET_PATH.parent / ".embeddings"
EVALUATION = Path("evaluation/retrieval")
VECTOR_SOURCE = [*SOURCE_FIELDS, "collection", "content_hash"]
VECTOR_FIELDS = {name: {"type": "keyword"} for name in (
    "chunk_id", "parent_id", "collection", "document_type", "law_number", "article_number", "content_hash",
)} | {"publication_year": {"type": "integer"}}


def embedder_for(model: str, device: str | None, batch_size: int = 16):
    return create_embedder(model, device=device, cache=CACHE_DIR / f"{model.replace('/', '_')}.sqlite", batch_size=batch_size)


def dimensions(model: str) -> int:
    return PRESETS[model].dimensions if model in PRESETS else int(model.rsplit("#", 1)[1])


async def add_mapping(index: str, model: str) -> dict:
    client = create_elasticsearch_client()
    try:
        await client.indices.put_mapping(index=index, properties=vector_mapping(dimensions(model)))
        return {"index": index, "dimensions": dimensions(model)}
    finally:
        await client.close()


async def embed(index: str, model: str, device: str | None, batch: int, limit: int | None) -> dict:
    """Pages through legal chunks without this model's vector (search_after on a
    point in time), so stopping and restarting never redoes finished work."""
    embedder = embedder_for(model, device, batch)
    name = embedder.name
    client = create_elasticsearch_client()
    pit = (await client.open_point_in_time(index=index, keep_alive="10m"))["id"]
    done, started, after = 0, time.perf_counter(), None
    query = {"bool": {"filter": [{"term": {"collection": "legal"}}],
                      "must_not": [{"term": {"embedding_model": name}}]}}
    try:
        while limit is None or done < limit:
            page = await client.search(
                pit={"id": pit, "keep_alive": "10m"}, query=query, size=batch * 8,
                sort=[{"chunk_id": "asc"}], search_after=after,
                source_includes=["title", "original_text"], track_total_hits=False,
            )
            hits = page["hits"]["hits"]
            if not hits:
                break
            after = hits[-1]["sort"]
            texts = [embedding_text(h["_source"].get("title"), h["_source"]["original_text"]) for h in hits]
            vectors = await asyncio.to_thread(embedder.embed_documents, texts)
            operations = []
            for hit, vector in zip(hits, vectors):
                operations += [{"update": {"_index": hit["_index"], "_id": hit["_id"]}},
                               {"doc": {"embedding": vector.tolist(), "embedding_model": name}}]
            response = await client.bulk(operations=operations, refresh=False)
            if response["errors"]:
                raise RuntimeError(next(i for i in response["items"] if i["update"].get("error")))
            done += len(hits)
            rate = done / (time.perf_counter() - started)
            print(f"embedded {done:,} ({rate:.1f}/s)", flush=True)
    finally:
        await client.close_point_in_time(id=pit)
        await client.close()
    return {"embedded": done, "model": name}


async def law_passages(client, index: str, page: int = 1000):
    """Every passage of a law, decree-law or organic law, in a stable order."""
    pit = (await client.open_point_in_time(index=index, keep_alive="30m"))["id"]
    after = None
    try:
        while hits := (await client.search(
            pit={"id": pit, "keep_alive": "30m"}, size=page, sort=[{"chunk_id": "asc"}], search_after=after,
            query={"bool": {"filter": [LEGAL_FILTER, {"terms": {"document_type": list(STATUTES)}}]}},
            source_includes=VECTOR_SOURCE, track_total_hits=False,
        ))["hits"]["hits"]:
            after = hits[-1]["sort"]
            yield [h["_source"] for h in hits]
    finally:
        await client.close_point_in_time(id=pit)


def passage_text(source: dict) -> str:
    return embedding_text(source.get("title"), source["original_text"])


async def build_index(index: str, out: str, model: str, device: str | None, batch: int, limit: int | None) -> dict:
    """Never writes to `index`. Vectors go to the SQLite cache first, so a stopped
    run resumes and a new corpus version only embeds the texts that changed."""
    embedder = embedder_for(model, device, batch)
    client = create_elasticsearch_client().options(request_timeout=120)
    done, wrote, started, seen = 0, 0, time.perf_counter(), set()
    try:
        if not await client.indices.exists(index=out):
            await client.indices.create(index=out, settings={"number_of_shards": 1, "number_of_replicas": 0}, mappings={
                "dynamic": False, "_source": {"excludes": ["embedding"]},
                "_meta": {"model": embedder.name, "source": index},
                "properties": VECTOR_FIELDS | vector_mapping(dimensions(model)),
            })
        meta = (await client.indices.get_mapping(index=out))[out]["mappings"].get("_meta", {})
        if meta.get("model") != embedder.name:
            raise SystemExit(f"{out} holds vectors of {meta.get('model')}: build a new version")
        async for sources in law_passages(client, index):
            ids = [s["chunk_id"] for s in sources]
            seen.update(ids)
            stored = await client.mget(index=out, ids=ids, source_includes=["content_hash"])
            current = {d["_id"]: d["_source"].get("content_hash") for d in stored["docs"] if d.get("found")}
            todo = [s for s in sources if s["chunk_id"] not in current or current[s["chunk_id"]] != s.get("content_hash")]
            if todo:
                vectors = await asyncio.to_thread(embedder.embed_documents, [passage_text(s) for s in todo])
                await async_bulk(client, (
                    {"_index": out, "_id": s["chunk_id"], "_source": s | {"embedding": v.tolist(), "embedding_model": embedder.name}}
                    for s, v in zip(todo, vectors)), max_retries=3, chunk_size=250)
                wrote += len(todo)
            done += len(sources)
            print(f"{done:,} read, {wrote:,} written ({done / (time.perf_counter() - started):.1f}/s)", flush=True)
            if limit and done >= limit:
                break
        await client.indices.refresh(index=out)
        return {"index": out, "model": embedder.name, "read": len(seen), "written": wrote,
                "count": (await client.count(index=out))["count"]}
    finally:
        await client.close()


async def candidate_pool(index: str, depth: int) -> tuple[list, dict, dict, dict, dict]:
    """Benchmark questions, qrels, each question's lexical top-`depth`, its
    pool (judged chunks + that ranking, the distractors) and the pool texts."""
    from scripts.lexical_experiments import load_sets
    from app.ai_engineering.legal_rag.retrieval import LexicalLegalRetriever

    questions, qrels = load_sets(None)
    client = create_elasticsearch_client()
    try:
        retriever = LexicalLegalRetriever(client, index)
        lexical = {q.id: [h.chunk_id for h in await retriever.search(q.query, top_k=depth)] for q in questions}
        pools = {q.id: list(dict.fromkeys([*qrels.get(q.id, {}), *lexical[q.id]])) for q in questions}
        ids = sorted({c for pool in pools.values() for c in pool})
        texts = {}
        for start in range(0, len(ids), 500):
            response = await client.mget(index=index, ids=ids[start:start + 500], source_includes=["title", "original_text"])
            texts |= {d["_id"]: embedding_text(d["_source"].get("title"), d["_source"]["original_text"])
                      for d in response["docs"] if d.get("found")}
    finally:
        await client.close()
    pools = {q: [c for c in pool if c in texts] for q, pool in pools.items()}
    lexical = {q: [c for c in ranking if c in texts] for q, ranking in lexical.items()}
    return questions, qrels, lexical, pools, texts


async def benchmark(index: str, models: list[str], device: str | None, depth: int, k: int) -> dict:
    questions, qrels, _, pools, texts = await candidate_pool(index, depth)
    ids = list(texts)
    position = {chunk: i for i, chunk in enumerate(ids)}
    results = {}
    for model in models:
        embedder = embedder_for(model, device)
        started = time.perf_counter()
        documents = embedder.embed_documents([texts[c] for c in ids])
        doc_seconds = time.perf_counter() - started
        ndcgs, rrs = [], []
        for question in questions:
            if not question.answerable or question.id not in qrels:
                continue
            pool = pools[question.id]
            vectors = documents[[position[c] for c in pool]]
            scores = vectors @ embedder.embed_query(question.query)
            ranked = [pool[i] for i in np.argsort(-scores)]
            metrics = evaluate_ranking(ranked, qrels[question.id], k=k)
            ndcgs.append(metrics.ndcg or 0.0)
            rrs.append(metrics.reciprocal_rank)
        results[model] = {
            "ndcg": round(float(np.mean(ndcgs)), 4), "mrr": round(float(np.mean(rrs)), 4),
            "questions": len(ndcgs), "pool_documents": len(ids),
            "documents_per_second": round(len(ids) / max(doc_seconds, 1e-9), 1),
        }
        print(model, results[model], flush=True)
    return results


async def benchmark_rerankers(index: str, models: list[str], device: str | None, depth: int, k: int) -> dict:
    """R02/R06: rerank each question's lexical top-`depth` and time it."""
    from app.infrastructure.rerankers import CrossEncoderReranker

    questions, qrels, lexical, _, texts = await candidate_pool(index, depth)
    results = {}
    for model in ["none", *models]:
        reranker = None if model == "none" else CrossEncoderReranker(model, device=device)
        ndcgs, rrs, seconds = [], [], []
        for question in questions:
            if not question.answerable or question.id not in qrels:
                continue
            pool = lexical[question.id]  # what a first stage would hand the reranker
            if reranker:
                started = time.perf_counter()
                scores = reranker.score(question.query, [texts[c] for c in pool])
                seconds.append(time.perf_counter() - started)
                pool = [pool[i] for i in np.argsort(-np.array(scores))]
            metrics = evaluate_ranking(pool, qrels[question.id], k=k)
            ndcgs.append(metrics.ndcg or 0.0)
            rrs.append(metrics.reciprocal_rank)
        results[model] = {
            "ndcg": round(float(np.mean(ndcgs)), 4), "mrr": round(float(np.mean(rrs)), 4), "questions": len(ndcgs),
            "p50_ms_per_query": round(1000 * float(np.median(seconds)), 1) if seconds else 0.0,
        }
        print(model, results[model], flush=True)
    return results


def export_pairs(runs: list[Path], out: Path) -> dict:
    """V14: positives from qrels, hard negatives from what a retriever ranked
    high but a person graded 0 (the `hard_negatives` of evaluation runs)."""
    from scripts.lexical_experiments import load_sets

    questions, qrels = load_sets(None)
    by_id = {q.id: q for q in questions}
    negatives: dict[str, list[str]] = {}
    for run in runs:
        for result in json.loads(run.read_text())["results"]:
            negatives.setdefault(result["query_id"], []).extend(result.get("hard_negatives", []))
    rows = [
        {"query": by_id[q].query, "positive": chunk, "negatives": sorted(set(negatives.get(q, [])))}
        for q, judgments in qrels.items() if q in by_id and (by_id[q].split or "dev") == "dev"
        for chunk, grade in judgments.items() if grade == 2
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return {"pairs": len(rows), "with_hard_negatives": sum(bool(r["negatives"]) for r in rows),
            "note": "chunk ids: resolve texts with `mget` before training; only the dev split is exported"}


def train(pairs: Path, model: str, out: Path, epochs: int) -> dict:
    """Minimal MultipleNegativesRankingLoss fine-tune; evaluate the result with
    `benchmark` on the test split before using it anywhere."""
    from datasets import Dataset
    from sentence_transformers import SentenceTransformer, SentenceTransformerTrainer, losses

    rows = [json.loads(line) for line in pairs.read_text().splitlines()]
    if not all("positive_text" in r for r in rows):
        raise SystemExit("pairs need `positive_text` (and optional `negative_text`); resolve chunk ids first")
    preset = PRESETS[model]
    base = SentenceTransformer(preset.model)
    data = Dataset.from_list([
        {"anchor": preset.query_prefix + r["query"], "positive": preset.document_prefix + r["positive_text"]} for r in rows
    ])
    trainer = SentenceTransformerTrainer(model=base, train_dataset=data, loss=losses.MultipleNegativesRankingLoss(base))
    trainer.args.num_train_epochs = epochs
    trainer.train()
    base.save(str(out))
    return {"saved": str(out), "pairs": len(rows)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("add-mapping", "build-index", "embed", "benchmark", "benchmark-rerankers", "export-pairs", "train"))
    parser.add_argument("--index", default=ElasticsearchSettings().ELASTICSEARCH_INDEX)
    parser.add_argument("--model", default="e5-small")
    parser.add_argument("--models", default="e5-small")
    parser.add_argument("--device", choices=("cpu", "cuda"))
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--depth", type=int, default=30, help="lexical distractors per question in the pool")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--runs", type=Path, nargs="*", default=[])
    parser.add_argument("--pairs", type=Path, default=EVALUATION / "training/pairs.jsonl")
    parser.add_argument("--out", default=str(EVALUATION / "training/model"), help="model folder, or the vector index to build")
    parser.add_argument("--epochs", type=int, default=1)
    args = parser.parse_args()

    if args.command == "add-mapping":
        result = asyncio.run(add_mapping(args.index, args.model))
    elif args.command == "build-index":
        result = asyncio.run(build_index(args.index, args.out, args.model, args.device, args.batch, args.limit))
    elif args.command == "embed":
        result = asyncio.run(embed(args.index, args.model, args.device, args.batch, args.limit))
    elif args.command == "benchmark":
        result = asyncio.run(benchmark(args.index, args.models.split(","), args.device, args.depth, args.k))
    elif args.command == "benchmark-rerankers":
        result = asyncio.run(benchmark_rerankers(args.index, args.models.split(","), args.device, args.depth, args.k))
    elif args.command == "export-pairs":
        result = export_pairs(args.runs, args.pairs)
    else:
        result = train(args.pairs, args.model, Path(args.out), args.epochs)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
