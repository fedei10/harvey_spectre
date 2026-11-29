
import json

from typing import Any

from app.schemas.legal_search import LegalSearchHit


DEFAULT_CONTEXT_BUDGET = 24_000


def serialize_context(
    payload: dict[str, Any],
) -> str:

    return json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def format_evidence(
    hit: LegalSearchHit,
    rank: int,
) -> dict[str, Any]:

    return {
        "citation_id": hit.chunk_id,
        "rank": rank,
        "parent_id": hit.parent_id,
        "title": hit.title,
        "document_type": hit.document_type,
        "law_number": hit.law_number,
        "article_number": hit.article_number,
        "publication_year": hit.publication_year,
        "jort_number": hit.jort_number,
        "source_path": hit.source_path,
        "page_range": hit.page_range,
        "source_line_ranges": [
            line.model_dump(mode="json")
            for line in hit.source_line_ranges
        ],
        "text": hit.original_text,
    }


def build_legal_context(
    hits: list[LegalSearchHit],
    max_chars: int = DEFAULT_CONTEXT_BUDGET,
) -> str:

    if max_chars <= 0:
        raise ValueError(
            "max_chars must be positive."
        )

    payload = {
        "status": (
            "no_matches"
            if not hits
            else "no_evidence_within_budget"
        ),
        "retrieved_count": len(hits),
        "evidence": [],
    }

    if len(serialize_context(payload)) > max_chars:
        raise ValueError(
            "Context budget is too small."
        )

    seen_ids: set[str] = set()

    for rank, hit in enumerate(hits, start=1):

        if hit.chunk_id in seen_ids:
            continue

        evidence = format_evidence(
            hit=hit,
            rank=rank,
        )

        candidate = {
            **payload,
            "status": "ok",
            "evidence": [
                *payload["evidence"],
                evidence,
            ],
        }

        if len(serialize_context(candidate)) > max_chars:
            continue

        payload = candidate

        seen_ids.add(hit.chunk_id)

    return serialize_context(payload)
