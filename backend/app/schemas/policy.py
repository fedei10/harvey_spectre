
import re

from dataclasses import dataclass
from enum import Enum

from .schemas import LegalSegment


class RetrievalCollection(str, Enum):

    LEGAL = "legal"
    CONTEXT = "context"
    BUSINESS = "business"
    REVIEW = "review"


@dataclass(frozen=True)
class IngestionDecision:

    collection: RetrievalCollection
    reasons: tuple[str, ...] = ()


ARABIC_PATTERN = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F"
    r"\u08A0-\u08FF\uFB50-\uFDFF"
    r"\uFE70-\uFEFF]"
)


def is_arabic_dominant(text: str) -> bool:

    if not ARABIC_PATTERN.search(text):
        return False

    letters = [
        char for char in text
        if char.isalpha()
    ]

    if not letters:
        return False

    arabic_letters = sum(
        1 for char in letters
        if ARABIC_PATTERN.fullmatch(char)
    )

    return arabic_letters / len(letters) > 0.5


def evaluate_segment(
    segment: LegalSegment,
) -> IngestionDecision:

    reasons = list(segment.review_flags)

    # Rule 1: French-first ingestion
    if segment.text_lang != "fr":
        reasons.append("unsupported_text_language")

        return IngestionDecision(
            collection=RetrievalCollection.REVIEW,
            reasons=tuple(reasons),
        )

    # Rule 2: Language metadata discrepancy
    if segment.lang != segment.text_lang:
        reasons.append("source_language_mismatch")

        return IngestionDecision(
            collection=RetrievalCollection.REVIEW,
            reasons=tuple(reasons),
        )

    # Rule 3: Actual text script
    if is_arabic_dominant(segment.text):
        reasons.append("arabic_dominant_text")

        return IngestionDecision(
            collection=RetrievalCollection.REVIEW,
            reasons=tuple(reasons),
        )

    # Rule 4: Suspected table of contents
    if "suspected_sommaire_entry" in reasons:

        return IngestionDecision(
            collection=RetrievalCollection.REVIEW,
            reasons=tuple(reasons),
        )

    # Rule 5: Short text warning
    if len(segment.text.strip()) < 100:
        reasons.append("short_text")

    # Rule 6: Primary legal knowledge
    if segment.kind in {"article", "act"}:

        collection = RetrievalCollection.LEGAL

    # Rule 7: Supporting legal context
    elif segment.kind in {
        "act_context",
        "act_signature",
    }:

        collection = RetrievalCollection.CONTEXT

    # Rule 8: Business announcements
    elif segment.kind == "announcement":

        collection = RetrievalCollection.BUSINESS

    # Rule 9: Unsupported document type
    else:

        collection = RetrievalCollection.REVIEW
        reasons.append("unsupported_segment_kind")

    return IngestionDecision(
        collection=collection,
        reasons=tuple(reasons),
    )
