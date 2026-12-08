"""French–Arabic publication alignment (D14).

The JORT appears in both languages with the same issue numbers. An act is
matched across languages by, in order of confidence:

1. its instrument reference ("loi 1999-71"), the same in both editions;
2. its type and signature date within the same year and issue, when that
   pair is unique on both sides.
"""
from collections import defaultdict
from dataclasses import dataclass

from app.schemas.legal_segment import LegalSegment
from app.ai_engineering.legal_rag.corpus.references import find_dates, find_instruments


@dataclass(frozen=True)
class ActKey:
    parent_id: str
    lang: str
    year: int
    issue: str
    reference: tuple[str, str] | None   # (type, number)
    dated: tuple[str, str] | None       # (type, ISO date)


@dataclass(frozen=True)
class Alignment:
    fr_parent: str
    ar_parent: str
    method: str          # "reference" or "type_date"
    confidence: float


def act_key(segment: LegalSegment) -> ActKey | None:
    """Key for the first segment of an act; None for anything else."""
    if segment.corpus != "journal-officiel" or segment.part != 1 or segment.kind not in ("act", "act_context"):
        return None
    head = f"{segment.title or ''}\n{segment.text[:400]}"
    references = find_instruments(head)
    reference = (references[0].type, references[0].number) if references and "-" in references[0].number else None
    dates = find_dates(head)
    kind = references[0].type if references else (segment.instrument_type or "").casefold() or None
    dated = (kind, dates[0].isoformat()) if kind and dates else None
    if not reference and not dated:
        return None
    return ActKey(segment.parent_id, segment.lang, segment.year, segment.issue, reference, dated)


class Aligner:
    def __init__(self) -> None:
        self._by_reference: dict = defaultdict(lambda: defaultdict(set))
        self._by_date: dict = defaultdict(lambda: defaultdict(set))

    def add(self, key: ActKey) -> None:
        if key.lang not in ("fr", "ar"):
            return
        if key.reference:
            self._by_reference[key.reference][key.lang].add(key.parent_id)
        if key.dated:
            self._by_date[(key.year, key.issue.lstrip("0"), key.dated)][key.lang].add(key.parent_id)

    def alignments(self) -> list[Alignment]:
        found: dict[str, Alignment] = {}
        for sides in self._by_reference.values():
            if len(sides["fr"]) == 1 and len(sides["ar"]) == 1:
                fr, ar = next(iter(sides["fr"])), next(iter(sides["ar"]))
                found[fr] = Alignment(fr, ar, "reference", 0.95)
        taken_ar = {a.ar_parent for a in found.values()}
        for sides in self._by_date.values():
            if len(sides["fr"]) == 1 and len(sides["ar"]) == 1:
                fr, ar = next(iter(sides["fr"])), next(iter(sides["ar"]))
                if fr not in found and ar not in taken_ar:
                    found[fr] = Alignment(fr, ar, "type_date", 0.75)
        return sorted(found.values(), key=lambda a: a.fr_parent)
