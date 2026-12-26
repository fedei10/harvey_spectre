"""Legal-aware lexical retrieval (roadmap Phase III, L01–L12).

`analyze_query` turns a question into a structured lexical intent;
`build_lexical_query` turns that intent into one Elasticsearch bool query.
Every feature is a `LexicalConfig` switch so L14's ablation can measure what
each one is worth on the benchmark instead of assuming it.
"""
import re
import unicodedata
from dataclasses import dataclass, field, fields, replace
from typing import Any

from app.ai_engineering.legal_rag.provisions import provision_refs
from app.ai_engineering.legal_rag.code_names import find_codes, later_versions, own_article
from app.ai_engineering.legal_rag.corpus.references import (
    canonical_article,
    find_articles,
    find_instruments,
)
from app.ai_engineering.legal_rag.query_normalization import normalize_legal_query

# L09: reviewed, bidirectional equivalences used in Tunisian legislation.
# Keep entries conservative: a wrong synonym silently costs precision.
LEGAL_SYNONYMS: tuple[tuple[str, ...], ...] = (
    ("sarl", "société à responsabilité limitée"),
    ("suarl", "société unipersonnelle à responsabilité limitée"),
    ("csc", "code des sociétés commerciales"),
    ("jort", "journal officiel de la république tunisienne"),
    ("licenciement", "rupture du contrat de travail"),
    ("salarié", "travailleur"),
    ("locataire", "preneur"),
    ("loyer", "prix du bail"),
    ("données personnelles", "données à caractère personnel"),
    ("tva", "taxe sur la valeur ajoutée"),
    ("irpp", "impôt sur le revenu des personnes physiques"),
    ("code du travail", "code de travail"),
    ("cnss", "caisse nationale de sécurité sociale"),
    ("cnrps", "caisse nationale de retraite et de prévoyance sociale"),
    ("marché public", "marchés publics", "commande publique"),
    ("fonctionnaire", "agent public"),
)
# One-way: the public's word -> the words the statutes use. Added to the query
# only when it cites no text. Leave out words that also have a legal meaning.
EVERYDAY_TERMS: tuple[tuple[str, str], ...] = (
    (r"sarl", "société à responsabilité limitée"),
    (r"cdd", "contrat de travail à durée déterminée"),
    (r"cdi", "contrat de travail à durée indéterminée"),
    (r"cnss", "sécurité sociale affiliation"),
    (r"renvoyée?s?|virée?s?", "licenciement rupture abusive contrat de travail"),
    (r"patron|boss", "employeur"),
    (r"salaire", "rémunération"),
    (r"blessée?s? au travail", "accidents du travail réparation"),
    (r"femmes? de ménage|employée?s? de maison|bonnes?", "travail domestique"),
    (r"retraite", "pension vieillesse"),
    (r"loyer", "bail location"),
    (r"propriétaire", "bailleur"),
    (r"permis de bâtir", "autorisation de construire"),
    (r"caméras?", "vidéosurveillance"),
    (r"données|vie privée", "données à caractère personnel"),
    (r"cannabis|drogues?|zatla", "stupéfiants"),
    (r"chansons?|musique|livres?|films?", "propriété littéraire et artistique œuvres"),
    (r"internet|en ligne|facebook", "systèmes d'information communication électronique"),
    (r"dettes|faillite", "redressement judiciaire procédures collectives"),
    (r"banque", "établissements bancaires"),
    (r"fumer|cigarettes?", "tabagisme tabac"),
    (r"handicap", "personnes handicapées"),
    (r"arnaquée?s?|défectueux", "protection du consommateur"),
    (r"racisme|raciste|couleur de peau", "discrimination raciale"),
    (r"manifestation|manifester", "réunions publiques cortèges manifestations attroupements"),
    (r"fusil|pistolet", "armes munitions"),
    (r"solaires?", "énergies renouvelables électricité"),
    (r"immatriculer", "immatriculation"),
)
STATUTES = ("loi", "loi organique", "decret-loi")
STATUTE_WEIGHT = 1.5  # measured: 1.5, 2 and 3 rank the same
NAMES_OTHER_TEXT = re.compile(r"\b(?:d[ée]crets?|arr[êe]t[ée]s?|circulaires?|ordonnances?|d[ée]cisions?|avis|jort)\b", re.I)
REFERENCE_BOOST = 60
QUOTED = re.compile(r"[«\"“]([^»\"”]{3,120})[»\"”]")
YEAR = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")


@dataclass(frozen=True)
class LexicalConfig:
    normalize: bool = True          # L01
    references: bool = True         # L02–L04 exact law and article matching
    phrases: bool = True            # L05
    minimum_should_match: str | None = "2<60%"  # L06
    field_weights: bool = True      # L07
    synonyms: bool = True           # L09
    everyday: bool = True           # public wording -> statutory wording
    prefer_statutes: bool = True    # laws before decrees when no text is named
    fuzzy: bool = True              # L10
    metadata_boosts: bool = True    # L11
    max_per_parent: int | None = 2  # L12; None keeps every chunk

    @classmethod
    def ablations(cls) -> dict[str, "LexicalConfig"]:
        """L14: the full config, a bare baseline, and each feature switched off."""
        full = cls()
        variants = {"full": full, "bare": cls(**{f.name: _off(f.name) for f in fields(cls)})}
        for f in fields(cls):
            variants[f"no_{f.name}"] = replace(full, **{f.name: _off(f.name)})
        return variants


def _off(name: str):
    return None if name in ("minimum_should_match", "max_per_parent") else False


@dataclass(frozen=True)
class QueryAnalysis:
    original: str
    text: str                                   # normalized free text
    law_numbers: tuple[str, ...] = ()           # canonical, "1999-71"
    instrument_types: tuple[str, ...] = ()
    articles: tuple[str, ...] = ()              # canonical, "1", "12 bis"
    years: tuple[int, ...] = ()
    phrases: tuple[str, ...] = ()               # quoted by the user
    expansions: tuple[str, ...] = field(default=())
    codes: tuple[str, ...] = ()                 # "code de commerce", "constitution"

    @property
    def names_a_text(self) -> bool:
        return bool(self.law_numbers or self.instrument_types or self.articles or NAMES_OTHER_TEXT.search(self.original))


POLITENESS = re.compile(
    r"\b(?:bonjour|bonsoir|salut|merci(?:\s+d'avance|\s+beaucoup)?|s'il\s+(?:vous|te)\s+pla[iî]t|svp"
    r"|(?:pourriez|pouvez)[- ]vous\s+m'aider(?:\s+s'il\s+vous\s+pla[iî]t)?|j'ai\s+une\s+question)\b[\s,.!?]*",
    re.IGNORECASE,
)
# Typos users make in the words that trigger reference matching.
KEYWORDS = ("article", "décret", "arrêté", "circulaire", "ordonnance", "organique")


def _one_edit(a: str, b: str) -> bool:
    """Damerau-Levenshtein distance <= 1 (substitution, insertion, deletion, swap)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    shorter, longer = sorted((a, b), key=len)
    return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))


def fix_keyword_typos(text: str) -> str:
    def repair(match: re.Match) -> str:
        word = match.group(0)
        folded = word.casefold()
        for keyword in KEYWORDS:
            if folded != keyword and len(folded) >= 5 and _one_edit(folded, keyword):
                return keyword
        return word
    return re.sub(r"[^\W\d_]{5,}", repair, text)


def normalize_query_text(query: str) -> str:
    """L01: Unicode, apostrophes, spacing, courtesy formulas, keyword typos,
    then the question-prefix rule."""
    query = unicodedata.normalize("NFKC", query).replace("’", "'").replace("`", "'")
    query = POLITENESS.sub(" ", query)
    query = fix_keyword_typos(re.sub(r"\s+", " ", query).strip())
    return normalize_legal_query(query) if query else query


def _expand(text: str) -> tuple[str, ...]:
    lowered = f" {text.casefold()} "
    found: list[str] = []
    for group in LEGAL_SYNONYMS:
        present = [term for term in group if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", lowered)]
        if present:
            found.extend(term for term in group if term not in present)
    return tuple(dict.fromkeys(found))


def analyze_query(query: str, config: LexicalConfig = LexicalConfig()) -> QueryAnalysis:
    text = normalize_query_text(query) if config.normalize else query.strip()
    instruments = find_instruments(text) if config.references else []
    articles = find_articles(text) if config.references else []
    analysis = QueryAnalysis(
        original=query,
        text=text,
        law_numbers=tuple(dict.fromkeys(i.number for i in instruments if "-" in i.number)),
        instrument_types=tuple(dict.fromkeys(i.type for i in instruments)),
        articles=tuple(dict.fromkeys(a.label for a in articles)),
        years=tuple(dict.fromkeys(int(y) for y in YEAR.findall(text))),
        phrases=tuple(p.strip() for p in QUOTED.findall(text)) if config.phrases else (),
        expansions=_expand(text) if config.synonyms else (),
        codes=find_codes(text) if articles else (),
    )
    if config.everyday and not analysis.names_a_text:
        added = [terms for words, terms in EVERYDAY_TERMS if re.search(rf"\b(?:{words})\b", text, re.I)]
        analysis = replace(analysis, text=" ".join([text, *added]))
    return analysis


def law_number_variants(number: str) -> list[str]:
    """Stored `law_number` keeps the source spelling: "57-1", "2016-71", "2016 - 71"."""
    year, serial = number.split("-")
    variants = [f"{year}-{serial}", f"{year} - {serial}", f"{year}- {serial}"]
    if year.startswith("19"):
        variants += [f"{year[2:]}-{serial}", f"{year[2:]} - {serial}"]
    return variants


def article_variants(label: str) -> list[str]:
    """Stored `article_number` keeps the source label: "premier", "1er", "unique", "2 bis"."""
    if label == "1":
        return ["1", "premier", "Premier", "1er", "PREMIER"]
    return list(dict.fromkeys([label, label.upper(), label.capitalize()]))


def build_lexical_query(
    analysis: QueryAnalysis, config: LexicalConfig = LexicalConfig(), filters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    # Measured (L14): summing title fields (most_fields, title^3) let a law's
    # title outscore the article that answers; best_fields + tie_breaker wins.
    weighted = ["title^1.5", "title.phrase", "content^1.2", "content.phrase", "section^0.5"]
    plain = ["title", "content"]
    match: dict[str, Any] = {
        "query": analysis.text,
        "fields": weighted if config.field_weights else plain,
        "type": "best_fields",
    }
    if config.field_weights:
        match["tie_breaker"] = 0.3
    if config.minimum_should_match:
        match["minimum_should_match"] = config.minimum_should_match
    must = [{"multi_match": match}]
    should: list[dict[str, Any]] = []

    if config.phrases:
        for phrase in (analysis.text, *analysis.phrases):
            should.append({"multi_match": {
                "query": phrase, "type": "phrase", "slop": 2,
                "fields": ["title.phrase^2", "content.phrase"], "boost": 2,
            }})
    if config.references:
        references: list[dict[str, Any]] = []
        # `terms` scores a flat boost while text scores reach ~100 on these
        # titles, so a matching reference must be worth more than any wording.
        for number in analysis.law_numbers:
            references.append({"terms": {"law_number": law_number_variants(number), "boost": REFERENCE_BOOST}})
        refs = provision_refs(analysis.codes, analysis.articles)
        if refs:
            references.append({"terms": {"provision_refs": sorted(refs), "boost": REFERENCE_BOOST * 2}})
        for label in analysis.articles:
            boost = REFERENCE_BOOST * 0.7 if analysis.law_numbers else 5
            references.append({"terms": {"article_number": article_variants(label), "boost": boost}})
            for code in analysis.codes:
                labels = article_variants(label)
                references.append({"constant_score": {
                    "filter": own_article(code, labels, analysis.years), "boost": REFERENCE_BOOST * 1.7}})
                references += [{"constant_score": {"filter": later, "boost": REFERENCE_BOOST * 1.5}}
                               for later in later_versions(code, labels)]
        if references:
            # L03/L04: a reference query matches on the reference alone too;
            # its wording must not be held to minimum_should_match.
            must = [{"bool": {"should": [must[0], *references], "minimum_should_match": 1}}]
    if config.synonyms:
        for expansion in analysis.expansions:
            should.append({"multi_match": {
                "query": expansion, "type": "phrase", "fields": ["title.phrase", "content.phrase"], "boost": 0.6,
            }})
    if config.fuzzy:
        should.append({"match": {"content": {
            "query": analysis.text, "fuzziness": "AUTO:5,9", "prefix_length": 2, "max_expansions": 20, "boost": 0.3,
        }}})
    if config.metadata_boosts:
        should.append({"terms": {"kind": ["article", "act"], "boost": 0.5}})
        for year in analysis.years:
            should.append({"term": {"publication_year": {"value": year, "boost": 1.5}}})

    query: dict[str, Any] = {"bool": {
        "must": must,
        "should": should,
        "filter": [{"term": {"collection": "legal"}}, *(filters or [])],
    }}
    if config.metadata_boosts:
        # Chunks the segmenter flagged (missing title, suspected sommaire…) rank lower, not out.
        # `title_from_heading` says where a code's title came from; it is not a defect.
        flagged = {"bool": {
            "filter": [{"exists": {"field": "review_flags"}}],
            "must_not": [{"term": {"review_flags": "title_from_heading"}}],
        }}
        query = {"boosting": {"positive": query, "negative": flagged, "negative_boost": 0.7}}
    if config.prefer_statutes and not analysis.names_a_text:
        query = {"function_score": {
            "query": query, "boost_mode": "multiply",
            "functions": [{"filter": {"terms": {"document_type": list(STATUTES)}}, "weight": STATUTE_WEIGHT}],
        }}
    return query


def diversify(hits: list, top_k: int, max_per_parent: int | None) -> list:
    """L12: prefer at most `max_per_parent` chunks of one act, keeping rank
    order; backfill with the skipped chunks when there is nothing else."""
    if not max_per_parent:
        return hits[:top_k]
    seen: dict[str, int] = {}
    kept, skipped = [], []
    for hit in hits:
        if seen.get(hit.parent_id, 0) < max_per_parent:
            seen[hit.parent_id] = seen.get(hit.parent_id, 0) + 1
            kept.append(hit)
        else:
            skipped.append(hit)
    return (kept + skipped)[:top_k]
