
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from elasticsearch import AsyncElasticsearch
from elasticsearch.helpers import async_streaming_bulk

from app.schemas.legal_document import NormalizedLegalDocument

from app.infrastructure.elasticsearch.serializer import (
    serialize_document,
)


def generate_bulk_actions(
    documents: Iterable[NormalizedLegalDocument],
    index_name: str,
) -> Iterator[dict[str, Any]]:

    for document in documents:

        record = serialize_document(document)

        yield {
            "_op_type": "index",
            "_index": index_name,
            "_id": document.segment.id,
            "_source": record,
        }


async def bulk_index_documents(
    client: AsyncElasticsearch,
    index_name: str,
    documents: Iterable[NormalizedLegalDocument],
    batch_size: int = 250,
    *,
    on_failure: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, int]:

    successful = 0
    failed = 0

    actions = generate_bulk_actions(
        documents,
        index_name,
    )

    async for success, result in async_streaming_bulk(
        client=client,
        actions=actions,
        chunk_size=batch_size,
        max_chunk_bytes=5 * 1024 * 1024,
        max_retries=3,
        initial_backoff=1,
        max_backoff=8,
        raise_on_error=False,
        raise_on_exception=True,
    ):

        if success:

            successful += 1

        else:

            failed += 1

            operation = next(iter(result.values()))
            if on_failure is not None:
                on_failure({
                "document_id": operation.get("_id"),
                "status": operation.get("status"),
                "error": operation.get("error"),
})

            print(
                f"FAILED: {operation.get('_id')} "
                f"Status: {operation.get('status')} "
                f"Error: {operation.get('error')}"
            )

        processed = successful + failed

        if processed % 1000 == 0:

            print(
                f"Processed: {processed:,} | "
                f"Success: {successful:,} | "
                f"Failed: {failed:,}"
            )

    return {
        "successful": successful,
        "failed": failed,
        "total": successful + failed,
    }
