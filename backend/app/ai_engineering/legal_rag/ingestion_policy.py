import re

from app.models.ingestion import IngestionDecision, RetrievalCollection
from app.schemas.legal_segment import LegalSegment


ARABIC_PATTERN = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F"
    r"\u08A0-\u08FF\uFB50-\uFDFF"
    r"\uFE70-\uFEFF]"
)


# Opinions and exchange regulations ("avis de change") carry legal weight and stay in legal search; other "avis" are notices
# (land boundaries, tenders, company meetings) that outrank the law they mention.
OFFICIAL_OPINION = re.compile(
    r"conseil constitutionnel|conseil d['’][ée]tat|conseil de la concurrence"
    r"|tribunal administratif|cour des comptes|avis de change\b",
    re.IGNORECASE,
)
COMPANY_NOTICE = re.compile(
    r"sous[- ]seings? priv|\bs\.?\s?s\.\s?p\b|registre d[ue] commerce|au capital (?:social )?de"
    r"|assembl[ée]e g[ée]n[ée]rale (?:extra)?ordinaire",
    re.IGNORECASE,
)
# Company statutes quoted in a notice are split into articles of their own.
COMPANY_STATUTE = re.compile(
    COMPANY_NOTICE.pattern + r"|capital social|si[èe]ge social|parts sociales"
    r"|\bassoci[ée]s\b|\bactionnaires\b",
    re.IGNORECASE,
)

COMPANY_DECISION = re.compile(
    r"d[ée]cisions?\b.{0,40}?\b(?:assembl[ée]e|collective|conseil d['’]administration"
    r"|associ[ée]s?|actionnaires|g[ée]rants?)\b",
    re.IGNORECASE,
)


def is_public_notice(segment: LegalSegment) -> bool:

    if segment.kind not in {"act", "article"}:
        return False

    if segment.instrument_type == "avis":
        if OFFICIAL_OPINION.search(
            f"{segment.title or ''} {segment.issuer or ''}"
        ):
            return False

        return (
            segment.kind == "act"
            or bool(COMPANY_STATUTE.search(segment.text))
        )

    if segment.instrument_type == "decision":
        return bool(
            COMPANY_DECISION.search(segment.title or "")
            and COMPANY_STATUTE.search(segment.text)
        )

    return (
        segment.kind == "act"
        and segment.instrument_type == "nomination"
        and bool(COMPANY_NOTICE.search(segment.text))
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

    # Public and company notices printed in the gazette
    if is_public_notice(segment):
        reasons.append("public_notice")

        return IngestionDecision(
            collection=RetrievalCollection.BUSINESS,
            reasons=tuple(reasons),
        )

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
