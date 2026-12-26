
import hashlib
from typing import Any

from app.schemas.legal_document import NormalizedLegalDocument
from app.models.ingestion import RetrievalCollection


def compute_content_hash(text: str) -> str:
    """Compute a deterministic SHA-256 hash of the original text."""

    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


def serialize_document(
    document: NormalizedLegalDocument,
) -> dict[str, Any]:

    """Convert a normalized document into an Elasticsearch record."""

    if document.collection == RetrievalCollection.REVIEW:
        raise ValueError(
            "Review documents cannot be serialized for retrieval"
        )

    segment = document.segment

    record = {

        # Identity
        "chunk_id": segment.id,
        "parent_id": segment.parent_id,
        "chunk_index": segment.part,

        # Content
        "title": segment.title,
        "content": document.search_text,
        "original_text": segment.text,
        "content_hash": compute_content_hash(segment.text),

        # Classification
        "collection": document.collection.value,
        "corpus": segment.corpus,
        "kind": segment.kind,

        # Legal metadata
        "document_type": segment.instrument_type,
        "law_number": segment.instrument_number,
        "article_number": segment.article_label,
        "issuer": segment.issuer,
        "section": segment.section,
        "tracking_id": segment.tracking_id,
        "enacting_formula": segment.enacting_formula,
        "claim_number": segment.claim_number,
        "governorate": segment.governorate,

        # Language
        "language": segment.text_lang,
        "source_language": segment.lang,

        # Publication
        "publication_year": segment.year,
        "jort_number": segment.issue,

        # Provenance
        "source_path": segment.source_path,

        "page_number": (
            segment.page_range[0]
            if segment.page_range
            else None
        ),

        "page_range": segment.page_range,

        "source_line_ranges": [
            line_range.model_dump(mode="json")
            for line_range in segment.source_line_ranges
        ],

        # Quality metadata
        "review_flags": segment.review_flags,

        "ingestion_reasons": list(
            document.ingestion_reasons
        ),

        # Additional source metadata
        "source_metadata": segment.model_dump(
            mode="json",
            exclude=set(type(segment).model_fields),
        ),
    }

    links = record["source_metadata"].pop("provision_links", None)
    if links:
        refs = {link["ref"] for link in links if link["role"] != "original"}
        if refs:
            record["provision_refs"] = sorted(refs)
        record["provision_links"] = links

    return {
        key: value
        for key, value in record.items()
        if value is not None
    }
