
from typing import Any

from elasticsearch import AsyncElasticsearch

from app.schemas.legal_search import LegalSearchHit


SOURCE_FIELDS = [
    "chunk_id",
    "parent_id",
    "title",
    "kind",
    "document_type",
    "law_number",
    "article_number",
    "original_text",
    "publication_year",
    "jort_number",
    "source_path",
    "page_range",
    "source_line_ranges",
]


def build_bm25_query(query: str) -> dict[str, Any]:

    return {
        "bool": {
            "must": [
                {
                    "multi_match": {
                        "query": query,
                        "fields": [
                            "title^2",
                            "content",
                        ],
                        "type": "best_fields",
                        "operator": "or",
                    }
                }
            ],
            "filter": [
                {
                    "term": {
                        "collection": "legal"
                    }
                }
            ],
        }
    }


async def execute_bm25_search(
    client: AsyncElasticsearch,
    index_name: str,
    query: str,
    top_k: int,
) -> list[LegalSearchHit]:

    response = await client.search(
        index=index_name,
        query=build_bm25_query(query),
        size=top_k,
        source_includes=SOURCE_FIELDS,
        track_total_hits=False,
    )

    results = []

    for hit in response["hits"]["hits"]:

        source = hit["_source"]

        result = LegalSearchHit.model_validate({
            **source,
            "score": hit["_score"],
        })

        results.append(result)

    return results
