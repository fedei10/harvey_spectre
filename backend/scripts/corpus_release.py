"""Dataset releases, incremental ingestion and index versions (D15–D17).

  build    snapshot the dataset: releases/<version>/{manifest.json,chunks.tsv}
  diff     added / changed / removed chunk ids between two releases
  apply    index the changes of a diff into an index (only legal-collection records)
  index    status | create <N> | promote <N> | rollback   for the ELASTICSEARCH_INDEX alias

    PYTHONPATH=. venv/bin/python scripts/corpus_release.py build v2 --releases ../dataset2/releases
    PYTHONPATH=. venv/bin/python scripts/corpus_release.py diff v1 v2 --releases ../dataset2/releases
    PYTHONPATH=. venv/bin/python scripts/corpus_release.py index create 2
    PYTHONPATH=. venv/bin/python scripts/corpus_release.py apply v1 v2 --index tunisian_legal_chunks_v1_v2
    PYTHONPATH=. venv/bin/python scripts/corpus_release.py index promote 2

`build`, `diff` and a dry `apply` need no Elasticsearch.
"""
import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

from app.core.data_config import DatasetSettings, ElasticsearchSettings
from app.repositories.legal_segments import iter_legal_segments
from app.ai_engineering.legal_rag.corpus.release import (
    ReleaseManifest, code_version, diff_releases, file_sha256, now_iso, read_chunk_hashes,
)
from app.infrastructure.elasticsearch.serializer import compute_content_hash

REPO = Path(__file__).resolve().parents[2]


def build(dataset: Path, releases: Path, version: str, notes: str) -> ReleaseManifest:
    directory = releases / version
    if (directory / "manifest.json").exists():
        raise SystemExit(f"Release {version} already exists; releases are immutable.")
    directory.mkdir(parents=True)
    corpora, languages, rows = Counter(), Counter(), []
    for segment in iter_legal_segments(dataset):
        corpora[segment.corpus] += 1
        languages[segment.lang] += 1
        rows.append(
            f"{segment.id}\t{compute_content_hash(segment.text)}"
            f"\t{compute_content_hash(segment.model_dump_json())}\n"
        )
    rows.sort()
    with (directory / "chunks.tsv").open("w", encoding="utf-8") as handle:
        handle.writelines(rows)
    manifest = ReleaseManifest(
        version=version, created_at=now_iso(), source_file=str(dataset), source_sha256=file_sha256(dataset),
        records=len(rows), by_corpus=dict(corpora), by_language=dict(languages),
        code_version=code_version(REPO), notes=notes,
    )
    manifest.write(directory)
    return manifest


def diff(releases: Path, old: str, new: str):
    return diff_releases(
        read_chunk_hashes(releases / old / "chunks.tsv", whole_record=True),
        read_chunk_hashes(releases / new / "chunks.tsv", whole_record=True),
    )


async def apply(dataset: Path, releases: Path, old: str, new: str, index: str, dry_run: bool) -> dict:
    from app.ai_engineering.legal_rag.ingestion_policy import evaluate_segment
    from app.ai_engineering.legal_rag.normalization import normalize_segment
    from app.models.ingestion import RetrievalCollection

    change = diff(releases, old, new)
    wanted = change.upserts
    documents, not_legal = [], []
    for segment in iter_legal_segments(dataset):
        if segment.id not in wanted:
            continue
        decision = evaluate_segment(segment)
        if decision.collection != RetrievalCollection.LEGAL:
            not_legal.append(segment.id)  # it may have been legal in the old release
            continue
        documents.append(normalize_segment(segment, decision))
    summary = {**change.summary(), "to_index": len(documents), "not_legal": len(not_legal)}
    if dry_run:
        return summary

    from elasticsearch.helpers import async_streaming_bulk
    from app.infrastructure.elasticsearch.bulk_indexer import bulk_index_documents
    from app.infrastructure.elasticsearch.client import create_elasticsearch_client

    client = create_elasticsearch_client()
    try:
        summary["indexed"] = await bulk_index_documents(client, index, documents)
        deleted = 0
        actions = ({"_op_type": "delete", "_index": index, "_id": chunk_id} for chunk_id in [*change.removed, *not_legal])
        async for ok, _ in async_streaming_bulk(client, actions, raise_on_error=False):
            deleted += ok  # a 404 for an id that was never indexed is fine
        summary["deleted"] = deleted
    finally:
        await client.close()
    return summary


async def index_command(action: str, version: int | None) -> dict:
    from app.infrastructure.elasticsearch import aliases
    from app.infrastructure.elasticsearch.client import create_elasticsearch_client

    alias = ElasticsearchSettings().ELASTICSEARCH_INDEX
    client = create_elasticsearch_client()
    try:
        if action == "create":
            return {"created": await aliases.create_version(client, alias, version)}
        if action == "promote":
            target = aliases.versioned_name(alias, version)
            return {"alias": alias, "now": target, "previous": await aliases.promote(client, alias, target)}
        if action == "rollback":
            return {"alias": alias, "now": await aliases.rollback(client, alias)}
        return {
            "alias": alias,
            "current": await aliases.current_index(client, alias),
            "versions": await aliases.list_versions(client, alias),
        }
    finally:
        await client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DatasetSettings().LEGAL_DATASET_PATH)
    parser.add_argument("--releases", type=Path, default=DatasetSettings().LEGAL_DATASET_PATH.parent / "releases")
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build")
    build_parser.add_argument("version")
    build_parser.add_argument("--notes", default="")
    for name in ("diff", "apply"):
        sub = commands.add_parser(name)
        sub.add_argument("old")
        sub.add_argument("new")
        if name == "apply":
            sub.add_argument("--index", required=True, help="target index (a new version, not the live alias)")
            sub.add_argument("--dry-run", action="store_true")
    index_parser = commands.add_parser("index")
    index_parser.add_argument("action", choices=("status", "create", "promote", "rollback"))
    index_parser.add_argument("version", type=int, nargs="?")
    args = parser.parse_args()

    if args.command == "build":
        result = build(args.dataset, args.releases, args.version, args.notes).__dict__
    elif args.command == "diff":
        result = diff(args.releases, args.old, args.new).summary()
    elif args.command == "apply":
        result = asyncio.run(apply(args.dataset, args.releases, args.old, args.new, args.index, args.dry_run))
    else:
        if args.action in ("create", "promote") and args.version is None:
            parser.error(f"index {args.action} needs a version number")
        result = asyncio.run(index_command(args.action, args.version))
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
