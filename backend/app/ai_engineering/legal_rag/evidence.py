"""Evidence grading and answer verification (roadmap A06, A09–A11, A19, J14–J16).

Rule-based judges with an optional model judge on top. Rules are cheap and
explainable; the model judge is asked for JSON and its failure falls back to
the rules, never to "everything is fine".
"""
import json
import re
import unicodedata
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from app.schemas.legal_search import LegalSearchHit
from app.ai_engineering.legal_rag.corpus.references import find_articles, find_instruments

Generate = Callable[[str], Awaitable[str]]
WORD = re.compile(r"\w{3,}")
CITATION = re.compile(r"\[([^\[\]]+?:[^\[\]]+?)\]")
STOP = frozenset(
    "les des une pour par sur dans avec sans aux est sont qui que quoi quel quelle quels quelles cette ces "
    "son ses leur leurs pas plus tout tous être avoir fait comme dont entre selon tunisie loi article".split()
)


def terms(text: str) -> set[str]:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    # Plural-insensitive ("droits" ~ "droit"); enough for overlap checks.
    return {w[:-1] if len(w) > 4 and w[-1] in "sx" else w for w in WORD.findall(text) if w not in STOP}


@dataclass(frozen=True)
class Grade:
    chunk_id: str
    label: str        # "relevant" | "partial" | "irrelevant"
    score: float
    reason: str


def rule_grade(question: str, hit: LegalSearchHit) -> Grade:
    """A06 baseline: reference agreement first, then term coverage."""
    from app.ai_engineering.legal_rag.lexical import normalize_query_text

    question = normalize_query_text(question) or question
    references = {r.number for r in find_instruments(question)}
    articles = {a.label for a in find_articles(question)}
    if references:
        from app.ai_engineering.legal_rag.lexical import law_number_variants
        number_match = any(hit.law_number in law_number_variants(n) for n in references if hit.law_number)
        if number_match and (not articles or (hit.article_number or "").casefold() in
                             {v.casefold() for a in articles for v in _article_variants(a)}):
            return Grade(hit.chunk_id, "relevant", 1.0, "reference matches")
        if number_match:
            return Grade(hit.chunk_id, "partial", 0.6, "same instrument, other article")
    wanted = terms(question)
    if not wanted:
        return Grade(hit.chunk_id, "partial", 0.5, "no content words to check")
    found = terms(f"{hit.title or ''} {hit.original_text}")
    coverage = len(wanted & found) / len(wanted)
    label = "relevant" if coverage >= 0.6 else "partial" if coverage >= 0.3 else "irrelevant"
    return Grade(hit.chunk_id, label, round(coverage, 3), f"{len(wanted & found)}/{len(wanted)} question terms")


def _article_variants(label: str) -> list[str]:
    from app.ai_engineering.legal_rag.lexical import article_variants
    return article_variants(label)


GRADE_PROMPT = """Évalue si chaque extrait aide à répondre à la question juridique.
Question : {question}
Extraits :
{items}
Réponds en JSON : {{"grades": [{{"id": "<id>", "label": "relevant|partial|irrelevant", "reason": "<court>"}}]}}"""


async def grade_evidence(question: str, hits: Sequence[LegalSearchHit], generate: Generate | None = None) -> list[Grade]:
    rules = [rule_grade(question, h) for h in hits]
    if generate is None or not hits:
        return rules
    items = "\n".join(f"- id={h.chunk_id} | {h.title or ''} | {h.original_text[:600]}" for h in hits)
    try:
        raw = await generate(GRADE_PROMPT.format(question=question, items=items))
        judged = {g["id"]: g for g in json.loads(raw[raw.index("{"): raw.rindex("}") + 1])["grades"]}
    except Exception:  # unparsable output or provider outage: the rules stand
        return rules
    merged = []
    for rule in rules:
        model = judged.get(rule.chunk_id)
        if model and model.get("label") in ("relevant", "partial", "irrelevant"):
            # A reference match is a fact; the model can't demote it.
            label = rule.label if rule.reason == "reference matches" else model["label"]
            merged.append(Grade(rule.chunk_id, label, rule.score, f"model: {model.get('reason', '')}"))
        else:
            merged.append(rule)
    return merged


def sufficient(grades_by_question: dict[str, list[Grade]]) -> tuple[bool, list[str]]:
    """A09: every (sub-)question needs at least one relevant passage."""
    missing = [q for q, grades in grades_by_question.items() if not any(g.label == "relevant" for g in grades)]
    return not missing, missing


@dataclass(frozen=True)
class Verification:
    cited: list[str]
    unknown_citations: list[str]          # J14: cited ids not in the evidence
    unsupported_sentences: list[str]      # A10/J15: claims with no support in what they cite
    uncited_sentences: list[str]
    relevance: float                      # A11: question terms the answer addresses
    abstained: bool

    @property
    def grounded(self) -> bool:
        return not self.unknown_citations and not self.unsupported_sentences

    def feedback(self) -> str:
        problems = []
        if self.unknown_citations:
            problems.append(f"citations inexistantes : {', '.join(self.unknown_citations)}")
        if self.unsupported_sentences:
            problems.append("affirmations non étayées par la source citée : " + " | ".join(self.unsupported_sentences[:3]))
        if self.relevance < 0.3 and not self.abstained:
            problems.append("la réponse ne traite pas la question posée")
        return "; ".join(problems)


SENTENCE = re.compile(r"(?<=[.!?؟])\s+")
ABSTAIN = re.compile(r"je ne (?:trouve|dispose)|aucun(?:e)? (?:texte|source|disposition)|pas (?:trouvé|en mesure)|لم أجد|لا تتوفر", re.I)


def verify_answer(question: str, answer: str, evidence: Sequence[LegalSearchHit], support_threshold: float = 0.35) -> Verification:
    by_id = {h.chunk_id: h for h in evidence}
    cited = list(dict.fromkeys(CITATION.findall(answer)))
    unknown = [c for c in cited if c not in by_id]
    unsupported, uncited = [], []
    for sentence in SENTENCE.split(answer):
        ids = [c for c in CITATION.findall(sentence) if c in by_id]
        claim = terms(CITATION.sub("", sentence))
        if len(claim) < 4:
            continue  # headings, transitions
        if not ids:
            uncited.append(sentence.strip())
            continue
        source = set().union(*(terms(f"{by_id[c].title or ''} {by_id[c].original_text}") for c in ids))
        if len(claim & source) / len(claim) < support_threshold:
            unsupported.append(sentence.strip())
    wanted = terms(question)
    relevance = len(wanted & terms(answer)) / len(wanted) if wanted else 1.0
    return Verification(cited, unknown, unsupported, uncited, round(relevance, 3), bool(ABSTAIN.search(answer)))


def abstention(language: str, missing: Sequence[str] = ()) -> str:
    """A19: say what is missing instead of guessing."""
    if language == "ar":
        return ("لم أجد في النصوص المنشورة بالرائد الرسمي المتوفرة لدي ما يكفي للإجابة بدقة"
                + (f" عن: {'، '.join(missing)}" if missing else "") + ". يُنصح بالرجوع إلى مختص قانوني.")
    return ("Je ne trouve pas, dans les textes du Journal officiel dont je dispose, de quoi répondre avec certitude"
            + (f" à : {' ; '.join(missing)}" if missing else "")
            + ". Je préfère ne pas avancer de réponse non sourcée ; un professionnel du droit pourra vous orienter.")
