"""Rule-based document classification (D03).

The roadmap's order: a transparent rule baseline first, a trained classifier
only once the D02 verified sample can measure it. Each rule names the
evidence it used, so disagreements are easy to review.
"""
import re
from dataclasses import dataclass

from app.schemas.legal_segment import LegalSegment
from app.ai_engineering.legal_rag.corpus.references import find_instruments
from app.ai_engineering.legal_rag.corpus.signals import measure, strip_markdown

DOCUMENT_CLASSES = (
    "organic_law", "law", "decree_law", "decree", "order", "circular",
    "appointment", "administrative_notice", "legal_announcement",
    "tribunal_notice", "summary", "annex_table", "signature", "other",
)

APPOINTMENT = re.compile(
    r"\b(?:est|sont)\s+nomm[ée]e?s?\b|\bnomination\b|\bmis(?:e)?\s+fin\s+aux\s+fonctions\b"
    r"|\bpromu(?:e|s)?\b|يسمى|تسمية|تكليف",
    re.IGNORECASE,
)
NOTICE = re.compile(
    r"\bavis\b|\bconcours\b|\brecrutement\b|\bappel\s+d'offres?\b|\bcommuniqu[ée]\b"
    r"|مناظرة|بلاغ|انتداب",
    re.IGNORECASE,
)
SUMMARY = re.compile(r"\bsommaire\b|\btable\s+des\s+mati[èe]res\b|الفهرس|المحتوى", re.IGNORECASE)
INSTRUMENT_CLASS = {
    "loi_organique": "organic_law", "loi_constitutionnelle": "law", "loi": "law",
    "decret_loi": "decree_law", "decret": "decree", "decret_gouvernemental": "decree",
    "decret_presidentiel": "decree", "arrete": "order", "circulaire": "circular",
}
DATASET_TYPES = {
    "loi": "law", "decret": "decree", "arrete": "order", "decret-loi": "decree_law",
    "circulaire": "circular", "قانون": "law", "أمر": "decree", "قرار": "order",
    "مرسوم": "decree_law", "منشور": "circular",
}


@dataclass(frozen=True)
class Classification:
    label: str
    evidence: str


def classify(segment: LegalSegment, signals=None) -> Classification:
    signals = signals or measure(segment.text)
    if segment.corpus == "annonces-legales" or segment.kind == "announcement":
        return Classification("legal_announcement", "corpus")
    if segment.corpus == "tribunal-immobilier" or segment.kind in ("tribunal_notice", "registration_claim"):
        return Classification("tribunal_notice", "corpus")
    if segment.kind == "act_signature":
        return Classification("signature", "kind")
    if "suspected_sommaire_entry" in segment.review_flags or SUMMARY.search(segment.text[:300]):
        return Classification("summary", "sommaire marker")
    if signals.table_line_ratio > 0.6 and signals.digit_ratio > 0.25:
        return Classification("annex_table", "numeric table")

    head = strip_markdown(f"{segment.title or ''}\n{segment.text[:600]}")
    if APPOINTMENT.search(head) and segment.kind != "article":
        return Classification("appointment", "appointment wording")
    references = find_instruments(segment.title or "") or find_instruments(segment.text[:300])
    if references:
        label = INSTRUMENT_CLASS.get(references[0].type)
        if label:
            return Classification(label, f"reference {references[0].raw!r}")
    if segment.instrument_type:
        label = DATASET_TYPES.get(segment.instrument_type.strip().casefold())
        if label:
            return Classification(label, "instrument_type field")
    if NOTICE.search(head):
        return Classification("administrative_notice", "notice wording")
    return Classification("other", "no rule matched")
