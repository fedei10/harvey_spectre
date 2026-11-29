import unicodedata

from app.schemas.legal_segment import LegalSegment
from app.schemas.legal_document import NormalizedLegalDocument

from app.models.ingestion import (
    IngestionDecision,
    RetrievalCollection,
)


def normalize_text(text: str) -> str:
    """Prepare text for retrieval without altering legal meaning."""

    text = unicodedata.normalize("NFC", text)

    text = " ".join(text.split())

    return text


def normalize_segment(
    segment: LegalSegment,
    decision: IngestionDecision,
) -> NormalizedLegalDocument:

    """Transform an accepted segment into a retrieval document."""

    if decision.collection == RetrievalCollection.REVIEW:
        raise ValueError(
            f"Segment requires review: {segment.id}"
        )

    search_text = normalize_text(segment.text)

    return NormalizedLegalDocument(
        segment=segment,
        collection=decision.collection,
        ingestion_reasons=decision.reasons,
        search_text=search_text,
    )