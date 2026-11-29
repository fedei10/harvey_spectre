
import argparse
import asyncio
from pathlib import Path

from elasticsearch import ConflictError

from app.core.data_config import ElasticsearchSettings

from app.models.ingestion import RetrievalCollection

from app.repositories.legal_segments import (
    iter_legal_segments,
)

from app.ai_engineering.legal_rag.ingestion_policy import (
    evaluate_segment,
)

from app.ai_engineering.legal_rag.normalization import (
    normalize_segment,
)

from app.infrastructure.elasticsearch.serializer import (
    serialize_document,
)

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)


def select_legal_document(dataset_path: Path):

    for segment in iter_legal_segments(dataset_path):

        decision = evaluate_segment(segment)

        if decision.collection != RetrievalCollection.LEGAL:
            continue

        if segment.kind != "article":
            continue

        if not segment.title:
            continue

        if len(segment.text) < 200:
            continue

        if decision.reasons:
            continue

        return normalize_segment(segment, decision)

    raise RuntimeError("No suitable legal article found.")


async def main(dataset_path: Path):

    settings = ElasticsearchSettings()

    index_name = settings.ELASTICSEARCH_INDEX

    client = create_elasticsearch_client()

    try:

        # 1. Select a real legal article

        print("Selecting a legal article...")

        document = select_legal_document(dataset_path)

        record = serialize_document(document)

        document_id = document.segment.id

        print(f"\nID: {document_id}")
        print(f"Title: {document.segment.title}")
        print(f"Collection: {document.collection.value}")
        print(f"Year: {document.segment.year}")
        print(f"Source: {document.segment.source_path}")

        # 2. Verify live mapping

        mapping = await client.indices.get_mapping(
            index=index_name
        )

        properties = mapping[index_name]["mappings"]["properties"]

        unknown_fields = set(record) - set(properties)

        if unknown_fields:
            raise RuntimeError(
                f"Unmapped fields: {unknown_fields}. "
                "Synchronize the mapping first."
            )

        # 3. Create document

        print("\n--- INDEXING ---")

        try:

            response = await client.create(
                index=index_name,
                id=document_id,
                document=record,
                refresh="wait_for",
            )

            print(f"Result: {response['result']}")
            print(f"Version: {response['_version']}")

        except ConflictError:

            print("Document already exists. Verifying content.")

        # 4. Retrieve document by ID

        print("\n--- DOCUMENT RETRIEVAL ---")

        retrieved = await client.get(
            index=index_name,
            id=document_id,
        )

        source = retrieved["_source"]

        assert source == record, (
            "Retrieved document differs from serialized document"
        )

        print(f"Found: {retrieved['found']}")
        print("Document integrity: PASSED")
        print("Original text and metadata: PRESERVED")

        # 5. Full-text search

        print("\n--- FULL-TEXT SEARCH ---")

        query_text = " ".join(
            document.search_text.split()[:15]
        )

        search_response = await client.search(
            index=index_name,
            size=1,
            query={
                "bool": {
                    "must": [
                        {
                            "match": {
                                "content": query_text
                            }
                        }
                    ],
                    "filter": [
                        {
                            "ids": {
                                "values": [document_id]
                            }
                        },
                        {
                            "term": {
                                "collection": "legal"
                            }
                        }
                    ]
                }
            }
        )

        hits = search_response["hits"]["hits"]

        assert hits, "Indexed document not found by search"

        hit = hits[0]

        assert hit["_id"] == document_id

        print(f"Query: {query_text}")
        print(f"Score: {hit['_score']}")
        print(f"Matched ID: {hit['_id']}")

        print("\n--- LEGAL EVIDENCE ---")

        print(source["original_text"][:1000])

        print("\n--- PROVENANCE ---")

        print(f"Source: {source['source_path']}")
        print(f"Pages: {source['page_range']}")
        print(f"Lines: {source['source_line_ranges']}")

        print("\nAll integration checks passed.")

    finally:

        await client.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "dataset",
        type=Path,
        help="Path to the legal JSONL dataset",
    )

    args = parser.parse_args()

    asyncio.run(main(args.dataset))
