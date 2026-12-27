import re
from typing import Any

from elasticsearch import AsyncElasticsearch

from app.schemas.legal_search import LegalSearchHit


SOURCE_FIELDS = [
    "chunk_id",
    "provision_links",
    "fr_chunk_id",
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

    return await execute_query(client, index_name, build_bm25_query(query), top_k)


async def execute_query(
    client: AsyncElasticsearch,
    index_name: str,
    query: dict[str, Any] | None,
    size: int,
    **search: Any,
) -> list[LegalSearchHit]:
    """Run a prebuilt query (lexical, kNN via `knn=`) and validate the hits."""

    if query is not None:
        search["query"] = query

    response = await client.search(
        index=index_name,
        size=size,
        source_includes=SOURCE_FIELDS,
        track_total_hits=False,
        **search,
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


LEGAL_COLLECTION = {"term": {"collection": "legal"}}

# Exact keyword fields the agent may filter on.
REFERENCE_FIELDS = (
    "law_number",
    "article_number",
    "jort_number",
    "publication_year",
)


def _to_hits(response: dict[str, Any]) -> list[LegalSearchHit]:
    # Sorted queries have no relevance score.
    return [
        LegalSearchHit.model_validate({
            **hit["_source"],
            "score": float(hit.get("_score") or 0.0),
        })
        for hit in response["hits"]["hits"]
    ]


async def fetch_arabic_editions(
    client: AsyncElasticsearch,
    index_name: str,
    french_ids: list[str],
) -> dict[str, LegalSearchHit]:
    """The Arabic passage of each French passage that has one, by French chunk id."""

    if not french_ids:
        return {}
    response = await client.search(
        index=index_name,
        query={"bool": {"filter": [{"terms": {"fr_chunk_id": french_ids}}, LEGAL_COLLECTION]}},
        size=len(french_ids),
        source_includes=SOURCE_FIELDS,
        track_total_hits=False,
    )
    return {hit.fr_chunk_id: hit for hit in _to_hits(response)}


CHUNK_POSITION = re.compile(r":L(\d+):(\d+)$")


def _position(hit: dict[str, Any]) -> tuple[int, int]:
    """Line then part. `chunk_index` is only the part number inside one article."""
    match = CHUNK_POSITION.search(hit["_id"])
    return (int(match[1]), int(match[2])) if match else (0, hit["_source"].get("chunk_index") or 0)


async def fetch_neighbor_chunks(
    client: AsyncElasticsearch,
    index_name: str,
    chunk_id: str,
    before: int,
    after: int,
) -> list[LegalSearchHit]:
    """The chunk and its neighbors in the same parent document, in order."""

    anchor = await client.search(
        index=index_name,
        query={"bool": {"filter": [{"term": {"chunk_id": chunk_id}}, LEGAL_COLLECTION]}},
        size=1,
        source_includes=["parent_id"],
    )
    hits = anchor["hits"]["hits"]
    if not hits:
        return []

    # ponytail: lists every id of the act (codes have ~1,000); store a document-wide
    # position in the index if an act ever exceeds the 10,000 result window.
    siblings = await client.search(
        index=index_name,
        query={"bool": {"filter": [{"term": {"parent_id": hits[0]["_source"]["parent_id"]}}, LEGAL_COLLECTION]}},
        size=10_000,
        source_includes=["chunk_index"],
        track_total_hits=False,
    )
    ids = [hit["_id"] for hit in sorted(siblings["hits"]["hits"], key=_position)]
    if chunk_id not in ids:
        return []
    position = ids.index(chunk_id)
    wanted = ids[max(0, position - before): position + after + 1]
    response = await client.search(
        index=index_name,
        query={"bool": {"filter": [{"terms": {"chunk_id": wanted}}, LEGAL_COLLECTION]}},
        size=len(wanted),
        source_includes=SOURCE_FIELDS,
        track_total_hits=False,
    )
    return sorted(_to_hits(response), key=lambda hit: wanted.index(hit.chunk_id))


async def lookup_legal_references(
    client: AsyncElasticsearch,
    index_name: str,
    references: dict[str, str | int],
    top_k: int,
    any_of: list[dict[str, Any]] | None = None,
) -> list[LegalSearchHit]:
    """Exact keyword lookup, newest publication first. `any_of` adds alternative filters."""

    terms = [
        {"term": {field: value}}
        for field, value in references.items()
        if field in REFERENCE_FIELDS and value not in (None, "")
    ]
    if any_of:
        terms.append({"bool": {"should": any_of, "minimum_should_match": 1}})
    if not terms:
        raise ValueError("At least one legal reference is required.")

    response = await client.search(
        index=index_name,
        query={"bool": {"filter": [*terms, LEGAL_COLLECTION]}},
        size=top_k,
        sort=[{"publication_year": "desc"}, {"chunk_index": "asc"}],
        source_includes=SOURCE_FIELDS,
        track_total_hits=False,
    )
    return _to_hits(response)
