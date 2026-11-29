
import argparse
import asyncio
import time

from collections import Counter
from pathlib import Path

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

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)

from app.infrastructure.elasticsearch.bulk_indexer import (
    bulk_index_documents,
)


def generate_sample(
    dataset_path: Path,
    min_year: int,
    max_year: int,
    per_year: int,
):

    year_counts = Counter()

    target = (
        max_year - min_year + 1
    ) * per_year

    selected = 0

    for segment in iter_legal_segments(dataset_path):

        if not min_year <= segment.year <= max_year:
            continue

        if year_counts[segment.year] >= per_year:
            continue

        decision = evaluate_segment(segment)

        if decision.collection != RetrievalCollection.LEGAL:
            continue

        document = normalize_segment(
            segment,
            decision,
        )

        year_counts[segment.year] += 1
        selected += 1

        yield document

        if selected >= target:
            break

    print("\n--- SELECTED DOCUMENTS BY YEAR ---")

    for year in range(min_year, max_year + 1):

        print(f"{year}: {year_counts[year]:,}")


async def main(
    dataset_path: Path,
    min_year: int,
    max_year: int,
    per_year: int,
):

    settings = ElasticsearchSettings()

    client = create_elasticsearch_client()

    started_at = time.perf_counter()

    try:

        index_name = settings.ELASTICSEARCH_INDEX

        print(f"Index: {index_name}")
        print(f"Years: {min_year}-{max_year}")
        print(f"Documents per year: {per_year}")

        documents = generate_sample(
            dataset_path,
            min_year,
            max_year,
            per_year,
        )

        result = await bulk_index_documents(
            client=client,
            index_name=index_name,
            documents=documents,
        )

        await client.indices.refresh(
            index=index_name
        )

        elapsed = time.perf_counter() - started_at

        print("\n--- INGESTION REPORT ---")

        print(f"Processed: {result['total']:,}")
        print(f"Successful: {result['successful']:,}")
        print(f"Failed: {result['failed']:,}")
        print(f"Elapsed: {elapsed:.2f} seconds")

        print(
            f"Throughput: "
            f"{result['total'] / elapsed:,.2f} docs/s"
        )

        count = await client.count(
            index=index_name
        )

        print(f"Index documents: {count['count']:,}")

        if result["failed"]:

            raise RuntimeError(
                "Some documents failed to index."
            )

    finally:

        await client.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("dataset", type=Path)

    parser.add_argument(
        "--min-year",
        type=int,
        default=2016,
    )

    parser.add_argument(
        "--max-year",
        type=int,
        default=2026,
    )

    parser.add_argument(
        "--per-year",
        type=int,
        default=100,
    )

    args = parser.parse_args()

    if args.min_year > args.max_year:
        parser.error("Invalid year range.")

    if args.per_year <= 0:
        parser.error("per-year must be positive.")

    asyncio.run(
        main(
            args.dataset,
            args.min_year,
            args.max_year,
            args.per_year,
        )
    )
