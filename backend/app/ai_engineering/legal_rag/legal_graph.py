"""Legal intelligence over the corpus (roadmap Phase VIII, J01–J12, J14, J16).

Turns titles and article texts into instruments and typed relations
(amends, supplements, repeals, cites, replaces article), then answers the
questions retrieval alone cannot: which version applied on a date, is this
text still in force, is a citation real, which rule outranks which.

Everything here is extraction by rules with the evidence chunk recorded on
every relation, so a person can check each edge. It is a starting graph,
not a consolidated code: J08 consolidation only replays article
replacements the text states verbatim ("est modifié comme suit : « … »").
"""
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from app.schemas.legal_segment import LegalSegment
from app.ai_engineering.legal_rag.corpus.references import (
    InstrumentReference, canonical_article, find_dates, find_instruments,
)

# J01: higher wins. Constitution > organic law > law = decree-law (legislative force) > decrees > orders > circulars.
HIERARCHY = {
    "constitution": 100, "loi_constitutionnelle": 95, "loi_organique": 90, "loi": 80, "decret_loi": 80,
    "decret_presidentiel": 60, "decret_gouvernemental": 60, "decret": 60, "ordonnance": 60,
    "arrete": 40, "circulaire": 20,
}
CORPUS_AUTHORITY = {"journal-officiel": 1.0, "tribunal-immobilier": 0.6, "annonces-legales": 0.4, "web": 0.1}

AMENDS = re.compile(r"\b(modifiant|complétant|portant\s+modification|portant\s+complément|modifiant\s+et\s+complétant)\b", re.I)
REPEALS = re.compile(r"\b(abrogeant|portant\s+abrogation|sont\s+abrogé(?:e)?s|est\s+abrogé(?:e)?|abrogé(?:e)?s?\s+(?:les\s+)?dispositions)\b", re.I)
CITES = re.compile(r"\bvu\s+(?:la|le|l')\b", re.I)
# "telle que modifiée par la loi n° …" describes the cited text's history.
PASSIVE = re.compile(r"\b(?:modifiée?s?|complétée?s?|abrogée?s?)\s+(?:et\s+complétée?s?\s+)?par\s+(?:la|le|l')?\s*$", re.I)
REPLACEMENT = re.compile(
    r"(?:les\s+dispositions\s+de\s+)?l'article\s+(?P<article>premier|1er|unique|\d{1,4}(?:\s*[-‐‑–]\s*\d{1,3})?(?:\s*(?:bis|ter|quater))?)"
    r"[^.:«]{0,160}?(?:est|sont)\s+(?:modifiée?s?|remplacée?s?|abrogée?s?\s+et\s+remplacée?s?)"
    r"[^:«]{0,60}(?:comme\s+suit|ainsi\s+qu'il\s+suit|par\s+les\s+dispositions\s+suivantes)\s*:\s*[«\"“]?(?P<text>.{20,3000}?)[»\"”]",
    re.I | re.S,
)
EFFECTIVE = re.compile(
    r"entre(?:ra)?\s+en\s+vigueur\s+(?P<when>(?:à\s+compter\s+d[ue]|à\s+partir\s+d[ue]|le|dès)\s+[^.;\n]{3,60})", re.I,
)
ON_PUBLICATION = re.compile(r"(?:dès|à compter de|à partir de)\s+(?:la date de\s+)?sa publication\b", re.I)


@dataclass(frozen=True)
class Instrument:
    """J02: one legal act, identified independently of how a title spells it."""
    id: str                      # "loi:1999-71" or "arrete:2016-03-14:<issuer>"
    type: str
    number: str | None
    signed: date | None          # J03: the date in the title
    title: str
    year: int
    issue: str
    corpus: str
    first_chunk: str

    @property
    def authority(self) -> float:
        """J11: hierarchy rank scaled by the publication's authority."""
        return HIERARCHY.get(self.type, 30) * CORPUS_AUTHORITY.get(self.corpus, 0.5)


@dataclass(frozen=True)
class Relation:
    source: str                   # instrument id
    target: str                   # instrument id
    kind: str                     # amends | repeals | cites | replaces_article
    article: str | None = None
    text: str | None = None       # replacement text for replaces_article
    effective: date | None = None
    evidence: str = ""            # chunk id the relation was read from


def instrument_id(reference: InstrumentReference) -> str:
    return f"{reference.type}:{reference.number}"


def identify(segment: LegalSegment) -> Instrument | None:
    """J02/J03 from the act's first segment: its own reference is the first in the title."""
    if segment.corpus != "journal-officiel" or segment.part != 1 or segment.kind not in ("act", "act_context"):
        return None
    title = (segment.title or segment.text.split("\n", 1)[0]).strip(" -*#|")
    references = find_instruments(title[:200])
    signed = find_dates(title[:200])
    # The act's own number opens its title; a later one is the text it amends.
    if references and "-" in references[0].number and references[0].start <= 3:
        own = references[0]
        return Instrument(instrument_id(own), own.type, own.number, own.date or (signed[0] if signed else None),
                          title.strip(), segment.year, segment.issue, segment.corpus, segment.id)
    kind = (segment.instrument_type or "").replace(" ", "_").replace("-", "_") or None
    if kind and signed:
        issuer = re.sub(r"\W+", "-", (segment.issuer or "inconnu").casefold())[:60]
        return Instrument(f"{kind}:{signed[0].isoformat()}:{issuer}", kind, None, signed[0], title.strip(),
                          segment.year, segment.issue, segment.corpus, segment.id)
    return None


def title_relations(instrument: Instrument) -> list[Relation]:
    """J05/J06 from the title: "Décret n° 65-387 …, modifiant le décret n° 60-200 …"."""
    relations = []
    references = find_instruments(instrument.title)
    targets = [r for r in references if instrument_id(r) != instrument.id]
    if not targets:
        return relations
    kind = "repeals" if REPEALS.search(instrument.title) else "amends" if AMENDS.search(instrument.title) else None
    if kind:
        relations += [Relation(instrument.id, instrument_id(t), kind, evidence=instrument.first_chunk) for t in targets]
    return relations


def text_relations(source: str, segment: LegalSegment, effective: date | None = None) -> list[Relation]:
    """J05/J06/J10 from article text, and J07 verbatim article replacements."""
    text = segment.text
    relations = []
    for reference in find_instruments(text):
        target = instrument_id(reference)
        if target == source or "-" not in reference.number:
            continue
        # The reference's own clause only: visas are one per line, and a title's
        # "modifiant" must not leak onto the "Vu la loi …" line below it.
        window = re.split(r"[\n;]", text[max(0, reference.start - 400): reference.start])[-1]
        if CITES.search(window) or PASSIVE.search(window[-80:]):
            kind = "cites"
        elif REPEALS.search(window):
            kind = "repeals"
        elif AMENDS.search(window):
            kind = "amends"
        else:
            kind = "cites" if segment.kind == "act_context" else None
        if kind:
            relations.append(Relation(source, target, kind, effective=effective, evidence=segment.id))
    targets = [r for r in find_instruments(text) if instrument_id(r) != source and "-" in r.number]
    for match in REPLACEMENT.finditer(text):
        if not targets:
            break
        # The closest instrument named before the replacement is its target.
        before = [r for r in targets if r.start < match.start()] or targets
        relations.append(Relation(
            source, instrument_id(before[-1]), "replaces_article", canonical_article(match["article"]),
            " ".join(match["text"].split()), effective, segment.id,
        ))
    return relations


def effective_date(text: str, published: date | None) -> date | None:
    """Only use a publication date for an explicit publication clause."""
    match = EFFECTIVE.search(text)
    if not match:
        return None
    when = match["when"]
    if ON_PUBLICATION.match(when):
        return published
    dates = find_dates(when)
    return dates[0] if len(dates) == 1 else None


@dataclass
class LegalGraph:
    """In-memory view used by tests, the builder and the research graph. The
    Postgres store (J13) holds the same rows for the API."""
    instruments: dict[str, Instrument] = field(default_factory=dict)
    relations: list[Relation] = field(default_factory=list)

    def incoming(self, target: str, kind: str | None = None) -> list[Relation]:
        return [r for r in self.relations if r.target == target and (kind is None or r.kind == kind)]

    def status(self, instrument: str, as_of: date | None = None) -> dict:
        """An undated change is a review lead. Absence of an edge proves nothing."""
        as_of = as_of or date.today()
        relations = self.incoming(instrument)
        visible = [r for r in relations if r.effective and r.effective <= as_of]
        pending = sorted({r.source for r in relations if not r.effective and r.kind != "cites"})
        return {"instrument": instrument, "as_of": as_of.isoformat(), "in_force": None,
                "repealed_by": [r.source for r in visible if r.kind == "repeals"],
                "amended_by": sorted({r.source for r in visible if r.kind in ("amends", "replaces_article")}),
                "undated": pending, "known": instrument in self.instruments}

    def article_versions(self, instrument: str, article: str) -> list[dict]:
        """Extracted replacement history. Keep undated sources available for review."""
        versions = [
            {"from": r.effective.isoformat() if r.effective else None,
             "by": r.source, "text": r.text, "evidence": r.evidence}
            for r in self.incoming(instrument, "replaces_article") if r.article == canonical_article(article)
        ]
        return sorted(versions, key=lambda v: v["from"] or "")

    def article_as_of(self, instrument: str, article: str, as_of: date) -> dict | None:
        """Find a dated replacement candidate, declining unresolved conflicts."""
        versions = self.article_versions(instrument, article)
        if any(v["from"] is None for v in versions):
            return None
        candidates = [v for v in versions if v["from"] <= as_of.isoformat()]
        if not candidates or len({v["text"] for v in candidates if v["from"] == candidates[-1]["from"]}) > 1:
            return None
        return candidates[-1]

    def conflicts(self) -> list[dict]:
        """J12: two different replacements of one article on the same date, and
        a lower-ranked act amending or repealing a higher-ranked one."""
        found = []
        by_article: dict[tuple, list[Relation]] = defaultdict(list)
        for relation in self.relations:
            if relation.kind == "replaces_article":
                by_article[(relation.target, relation.article, relation.effective)].append(relation)
            source, target = self.instruments.get(relation.source), self.instruments.get(relation.target)
            if relation.kind in ("amends", "repeals", "replaces_article") and source and target \
                    and HIERARCHY.get(source.type, 0) < HIERARCHY.get(target.type, 0):
                found.append({"kind": "hierarchy", "source": source.id, "target": target.id, "evidence": relation.evidence})
        for (target, article, when), relations in by_article.items():
            if len({r.text for r in relations}) > 1:
                found.append({"kind": "same_day_replacements", "target": target, "article": article,
                              "date": when.isoformat() if when else None, "sources": [r.source for r in relations]})
        return found

    def validate_citations(self, text: str) -> list[dict]:
        """J14: every instrument an answer names should exist in the corpus."""
        return [
            {"reference": r.raw, "id": instrument_id(r), "known": instrument_id(r) in self.instruments}
            for r in find_instruments(text) if "-" in r.number
        ]

    def uncertainty_notes(self, instruments: Iterable[str], as_of: date | None = None) -> list[str]:
        """J16: plain-language warnings for the answer footer."""
        notes = []
        for instrument in dict.fromkeys(instruments):
            status = self.status(instrument, as_of)
            label = instrument.replace("_", " ").replace(":", " n° ", 1)
            if status["undated"]:
                notes.append(f"{label} : changement à vérifier, date d’effet inconnue "
                             f"({', '.join(status['undated'])}).")
            if status["repealed_by"]:
                notes.append(f"{label} abrogation possible à vérifier dans {', '.join(status['repealed_by'])}.")
            elif status["amended_by"]:
                notes.append(f"{label} modification possible dans {', '.join(status['amended_by'][-3:])} ; "
                             "vérifiez la version applicable.")
        return notes


def build_graph(segments: Iterable[LegalSegment]) -> LegalGraph:
    graph = LegalGraph()
    current: Instrument | None = None
    for segment in segments:
        found = identify(segment)
        if found:
            current = found
            graph.instruments.setdefault(found.id, found)
            graph.relations += title_relations(found)
        if current and segment.parent_id == current.first_chunk.rsplit(":", 3)[0]:
            effective = effective_date(segment.text, None) if segment.kind == "article" else None
            graph.relations += text_relations(current.id, segment, effective)
    # The title and the visas often state the same edge twice.
    graph.relations = list({(r.source, r.target, r.kind, r.article, r.text): r for r in graph.relations}.values())
    return graph
