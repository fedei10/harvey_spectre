"""Index the Arabic edition of the laws, for questions asked in Arabic.

    python3 dataset2/segmentation.py --lang ar --output dataset2/derived/ar-v1/segments.jsonl   # journal only is used
    cd backend && PYTHONPATH=. venv/bin/python -m scripts.build_arabic_index --out tunisian_legal_ar_v1 --device cuda

Laws, organic laws and decree-laws only. Each Arabic passage is paired with the
French passage of the same act and article (`fr_chunk_id`) when their vectors
agree, so search can show the official Arabic wording of a French result.
The French indexes are only read. Vectors are cached: a stopped run resumes.
"""
import argparse
import asyncio
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
from elasticsearch.helpers import async_bulk

from app.ai_engineering.legal_rag.dense import vector_mapping
from app.ai_engineering.legal_rag.normalization import normalize_text
from app.core.data_config import DatasetSettings, ElasticsearchSettings
from app.infrastructure.elasticsearch.client import create_elasticsearch_client
from app.infrastructure.elasticsearch.serializer import compute_content_hash
from scripts.dense_tools import VECTOR_FIELDS, dimensions, embedder_for, law_passages, passage_text

TYPES = {"قانون": "loi", "قانون أساسي": "loi organique", "مرسوم": "decret-loi"}
LABELS = {"الأول": "1", "الاول": "1", "الوحيد": "unique", "premier": "1", "1er": "1"}
MIN_CHARS = 80
INNER_ARTICLE = re.compile(r"(?m)^(?=[\W_]*(?:ال)?فصل\s+\d)")
# Same act and article, but a different paragraph or a bad article label scores lower.
MIN_PAIR_SIMILARITY = 0.6


def label(value: str | None) -> str | None:
    return LABELS.get(value, value) if value else None


def arabic_laws(path: Path) -> list[dict]:
    """Search records of the laws in a segmentation export, without contents-page copies."""
    acts = defaultdict(list)
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            if (row["corpus"] == "journal-officiel" and row["lang"] == row["text_lang"] == "ar"
                    and row.get("instrument_type") in TYPES and row.get("instrument_number")
                    and row["kind"] in ("article", "act") and "suspected_sommaire_entry" not in row["review_flags"]):
                acts[(row["instrument_type"], row["instrument_number"])].append(row)
    records = []
    for rows in acts.values():
        # An act printed with its articles makes the copies without articles redundant.
        if any(r["kind"] == "article" for r in rows):
            rows = [r for r in rows if r["kind"] == "article"]
        records += [record(r) for r in rows if len(r["text"].strip()) >= MIN_CHARS]
    return records


def record(row: dict) -> dict:
    return {
        "chunk_id": row["id"], "parent_id": row["parent_id"], "chunk_index": row["part"],
        "title": normalize_text(re.sub(r"[\s.]*\(\d\)[\s.]*$", "", row.get("title") or "")),
        "content": normalize_text(row["text"]), "original_text": row["text"],
        "content_hash": compute_content_hash(row["text"]), "collection": "legal", "kind": row["kind"],
        "document_type": TYPES[row["instrument_type"]], "law_number": row["instrument_number"],
        "article_number": label(row.get("article_label")), "language": "ar",
        "publication_year": row["year"], "jort_number": row["issue"], "source_path": row["source_path"],
        "page_range": row["page_range"], "source_line_ranges": row["source_line_ranges"],
    }


def split_inner_articles(passage: dict) -> list[dict]:
    """A law that rewrites part of a code prints many articles inside one of its own.
    One vector cannot represent them all, so each becomes a passage of that article."""
    pieces = [t.strip() for t in INNER_ARTICLE.split(passage["original_text"])]
    pieces = [t for t in pieces if len(t) >= MIN_CHARS]
    if len(passage["original_text"]) < 2000 or len(pieces) < 2:
        return [passage]
    stem, part = passage["chunk_id"].rsplit(":", 1)
    return [passage | {"chunk_id": f"{stem}:{int(part) * 100 + i}", "chunk_index": int(part) * 100 + i, "original_text": t,
                       "content": normalize_text(t), "content_hash": compute_content_hash(t)} for i, t in enumerate(pieces, 1)]


def pair(arabic: list[dict], arabic_vectors, french: list[dict], french_vectors, threshold=MIN_PAIR_SIMILARITY) -> dict[str, tuple[str, float]]:
    """Arabic chunk id -> (French chunk id, similarity), one to one, best pairs first."""
    places = defaultdict(list)
    for i, passage in enumerate(french):
        places[key(passage)].append(i)
    candidates = sorted(((float(arabic_vectors[a] @ french_vectors[f]), a, f) for a, passage in enumerate(arabic)
                         for f in places.get(key(passage), ())), reverse=True)
    pairs, used = {}, set()
    for score, a, f in candidates:
        if score >= threshold and arabic[a]["chunk_id"] not in pairs and f not in used:
            pairs[arabic[a]["chunk_id"]] = (french[f]["chunk_id"], score)
            used.add(f)
    return pairs


def law_of(passage: dict) -> tuple:
    return passage["document_type"], passage["law_number"]


def missing_in_french(arabic: list[dict], french: list[dict]) -> set[tuple]:
    """Laws whose French text is absent, or lacks most of the articles."""
    def articles(passages):
        found = defaultdict(set)
        for p in passages:
            found[law_of(p)].add(label(p.get("article_number")))
        return found
    have = articles(french)
    return {law for law, labels in articles(arabic).items() if len(have.get(law, ())) < len(labels) / 2}


def key(passage: dict) -> tuple:
    # Same gazette issue: a code reprinted later may carry amended articles.
    return (passage["document_type"], passage.get("law_number"), label(passage.get("article_number")),
            passage["publication_year"], passage["jort_number"].lstrip("0"))


async def build(segments: Path, index: str, out: str, model: str, device: str | None, dry_run: bool) -> dict:
    embedder = embedder_for(model, device)
    client = create_elasticsearch_client().options(request_timeout=120)
    try:
        if not dry_run and await client.indices.exists(index=out):
            raise SystemExit(f"{out} exists: build a new version")
        arabic = arabic_laws(segments)
        numbers = {r["law_number"] for r in arabic}
        french = [s async for page in law_passages(client, index) for s in page if s.get("law_number") in numbers]
        print(f"{len(arabic):,} Arabic and {len(french):,} French passages", flush=True)
        missing = missing_in_french(arabic, french)
        arabic = [r | {"fr_missing": law_of(r) in missing} for r in arabic]
        arabic = [piece for r in arabic for piece in (split_inner_articles(r) if r["fr_missing"] else [r])]
        vectors = await asyncio.to_thread(embedder.embed_documents, [passage_text(r) for r in arabic])
        french_vectors = await asyncio.to_thread(embedder.embed_documents, [passage_text(r) for r in french])
        pairs = pair(arabic, vectors, french, french_vectors)
        result = {"index": out, "passages": len(arabic), "laws": len(numbers), "paired": len(pairs),
                  "laws_missing_in_french": sorted(number for _, number in missing)}
        if dry_run:
            every = pair(arabic, vectors, french, french_vectors, threshold=-1)
            scores = np.array([s for _, s in every.values()])
            texts = {p["chunk_id"]: p["original_text"] for p in [*arabic, *french]}
            for low, high in ((0, .5), (.5, .55), (.55, .6), (.6, .65), (.65, .7), (.7, 1)):
                inside = [(a, f) for a, (f, s) in every.items() if low <= s < high]
                print(f"\n== {low}-{high}: {len(inside)}")
                for a, f in inside[:: max(1, len(inside) // 3)][:3]:
                    print("  ", a, "|", texts[a][:150].replace("\n", " "), "\n   ", texts[f][:150].replace("\n", " "))
            return result | {"median": round(float(np.median(scores)), 3)}
        await client.indices.create(index=out, settings={"number_of_shards": 1, "number_of_replicas": 0}, mappings={
            "dynamic": False, "_source": {"excludes": ["embedding"]}, "_meta": {"model": embedder.name, "source": str(segments)},
            "properties": VECTOR_FIELDS | vector_mapping(dimensions(model)) | {
                "chunk_index": {"type": "integer"}, "jort_number": {"type": "keyword"}, "fr_chunk_id": {"type": "keyword"}, "fr_missing": {"type": "boolean"},
                "title": {"type": "text", "analyzer": "arabic"}, "content": {"type": "text", "analyzer": "arabic"},
            },
        })
        await async_bulk(client, ({"_index": out, "_id": r["chunk_id"], "_source": r | {"embedding": v.tolist()} | (
            {"fr_chunk_id": pairs[r["chunk_id"]][0]} if r["chunk_id"] in pairs else {})}
            for r, v in zip(arabic, vectors)), chunk_size=250)
        await client.indices.refresh(index=out)
        return result | {"count": (await client.count(index=out))["count"]}
    finally:
        await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--segments", type=Path, default=DatasetSettings().LEGAL_DATASET_PATH.parent / "derived/ar-v1/segments.jsonl")
    parser.add_argument("--index", default=ElasticsearchSettings().ELASTICSEARCH_INDEX)
    parser.add_argument("--out", default="tunisian_legal_ar_v1")
    parser.add_argument("--model", default="bge-m3")
    parser.add_argument("--device", choices=("cpu", "cuda"))
    parser.add_argument("--dry-run", action="store_true", help="embed and show sample pairs, write no index")
    args = parser.parse_args()
    print(json.dumps(asyncio.run(build(args.segments, args.index, args.out, args.model, args.device, args.dry_run)), indent=1))
