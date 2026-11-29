
import asyncio
import time

from app.core.data_config import ElasticsearchSettings

from app.infrastructure.elasticsearch.client import (
    create_elasticsearch_client,
)

from app.ai_engineering.legal_rag.retrieval import (
    BM25LegalRetriever,
)


async def main():

    settings = ElasticsearchSettings()

    client = create_elasticsearch_client()

    retriever = BM25LegalRetriever(
        client=client,
        index_name=settings.ELASTICSEARCH_INDEX,
    )

    try:

        print("=" * 60)
        print("HARVEY SPECTRE — BM25 LEGAL RETRIEVAL")
        print("=" * 60)

        count = await client.count(
            index=settings.ELASTICSEARCH_INDEX,
            query={
                "term": {
                    "collection": "legal"
                }
            },
        )

        print(
            f"Available legal documents: "
            f"{count['count']:,}"
        )

        while True:

            query = input("\nLegal question > ").strip()

            if query.lower() in {"exit", "quit"}:
                break

            if not query:
                continue

            started_at = time.perf_counter()

            results = await retriever.search(
                query=query,
                top_k=5,
            )

            elapsed = (
                time.perf_counter() - started_at
            ) * 1000

            print(f"\nRetrieved: {len(results)}")
            print(f"Latency: {elapsed:.2f} ms")

            if not results:

                print("No matching legal documents.")
                continue

            for rank, result in enumerate(
                results,
                start=1,
            ):

                print("\n" + "=" * 60)

                print(f"RANK: {rank}")
                print(f"Score: {result.score:.4f}")

                print(f"ID: {result.chunk_id}")
                print(f"Title: {result.title}")
                print(f"Type: {result.document_type}")
                print(f"Law: {result.law_number}")
                print(f"Article: {result.article_number}")

                print(
                    f"Year: {result.publication_year}"
                )

                print(f"JORT: {result.jort_number}")
                print(f"Pages: {result.page_range}")
                print(f"Source: {result.source_path}")

                print("\nLEGAL EVIDENCE:\n")

                print(result.original_text[:1000])

    finally:

        await client.close()


if __name__ == "__main__":

    asyncio.run(main())
