"""Query understanding before retrieval (roadmap Phase VI, Q01–Q12).

Rules first, model second: every step has a deterministic baseline, and the
optional `generate` callable (any LLM, `async (prompt) -> text`) only adds
rewrites on top. A failed or slow model call degrades to the rules.
"""
import asyncio
import json
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from app.ai_engineering.legal_rag.corpus.references import find_articles, find_instruments
from app.ai_engineering.legal_rag.corpus.signals import detect_script
from app.ai_engineering.legal_rag.lexical import analyze_query

Generate = Callable[[str], Awaitable[str]]

INTENTS = {
    # Order matters: the first match wins.
    "greeting": r"^\s*(?:bonjour|bonsoir|salut|merci|hello|hi|السلام|مرحبا|شكرا)\b[\s!.,]*$",
    "temporal": r"\ben vigueur\b|\babrog|\bmodifi|\bavant\b|\baprès\b|\bdepuis\b|\bactuel|\btoujours\b|ساري|ألغي|نقح|حاليا",
    "penalty": r"\bsanction|\bamende|\bpeine|\bemprisonnement|\binfraction|\bpénal|عقوبة|خطية|سجن",
    "procedure": r"^\s*comment\b|\bprocédure|\bétapes?\b|\bdémarche|\bformalités|\bdossier\b|كيف|إجراءات",
    "definition": r"qu'est-ce qu|\bdéfini|\bsignifie|\bnotion de\b|ما هو|ما هي|تعريف",
    "rights_obligations": r"\bdroits?\b|\bobligations?\b|\bpeut-il\b|\bdoit-il\b|\bai-je le droit|حقوق|واجبات",
    "comparison": r"\bdifférence\b|\bcompar|\bversus\b|\bvs\b|الفرق",
}
ANAPHORA = re.compile(
    r"\b(?:cette|ce|cet|la même|ladite|ledit|précédente?|susvisée?|celle-ci|celui-ci)\s+"
    r"(?:loi|décret|arrêté|texte|article|disposition|circulaire)|\bson article\b|\bses articles\b"
    r"|هذا القانون|هذا الأمر|هذا الفصل|نفس القانون",
    re.IGNORECASE,
)
CURRENT = re.compile(r"\ben vigueur\b|\bactuel(?:le)?(?:ment)?\b|\baujourd'hui\b|ساري|حاليا", re.IGNORECASE)
BEFORE = re.compile(r"\bavant\s+(?:le\s+|l'année\s+)?(\d{4})|قبل\s+(?:سنة\s+)?(\d{4})", re.IGNORECASE)
AFTER = re.compile(r"\b(?:après|depuis)\s+(?:le\s+|l'année\s+)?(\d{4})|(?:بعد|منذ)\s+(?:سنة\s+)?(\d{4})", re.IGNORECASE)
IN_YEAR = re.compile(r"\ben\s+(\d{4})\b|سنة\s+(\d{4})", re.IGNORECASE)
GENERIC = re.compile(r"^\s*(?:la\s+)?(?:loi|décret|article|code|texte|القانون|الفصل)\s*\??\s*$", re.IGNORECASE)

# Q12: legal terms for Arabic questions against a French-indexed corpus.
AR_FR_GLOSSARY = {
    "قانون": "loi", "أمر": "décret", "قرار": "arrêté", "منشور": "circulaire", "مرسوم": "décret-loi",
    "الفصل": "article", "مجلة الشغل": "code du travail", "مجلة الشركات التجارية": "code des sociétés commerciales",
    "طرد": "licenciement", "عامل": "travailleur", "أجير": "salarié", "مؤجر": "employeur", "كراء": "bail",
    "متسوغ": "locataire", "ضريبة": "impôt", "شركة": "société", "عقد": "contrat", "عقوبة": "sanction",
    "المعطيات الشخصية": "données à caractère personnel", "الجمعيات": "associations", "الزواج": "mariage",
    "الطلاق": "divorce", "الميراث": "succession", "الجنسية": "nationalité",
}


@dataclass(frozen=True)
class TemporalConstraint:
    """Q09: a publication window, and whether the user wants the law in force now."""
    year_from: int | None = None
    year_to: int | None = None
    current: bool = False

    def filters(self) -> list[dict]:
        bounds = {k: v for k, v in (("gte", self.year_from), ("lte", self.year_to)) if v}
        return [{"range": {"publication_year": bounds}}] if bounds else []


@dataclass
class QueryPlan:
    original: str
    language: str                       # Q01: "fr", "ar", "mixed"
    intent: str                         # Q02
    standalone: str                     # Q10: resolved against the conversation
    searches: list[str] = field(default_factory=list)   # Q03–Q07, Q12: every query to run
    temporal: TemporalConstraint = field(default_factory=TemporalConstraint)
    needs_clarification: str | None = None              # Q11: question to ask back
    use_hyde: bool = False                              # Q08
    notes: list[str] = field(default_factory=list)      # what each step did, for the trace


def detect_language(text: str) -> str:
    script = detect_script(text)
    return {"ar": "ar", "fr": "fr"}.get(script, "mixed" if script == "mixed" else "fr")


def classify_intent(text: str) -> str:
    if find_instruments(text) or find_articles(text):
        return "exact_reference"
    for intent, pattern in INTENTS.items():
        if re.search(pattern, text, re.IGNORECASE):
            return intent
    return "legal_question"


def temporal_constraint(text: str) -> TemporalConstraint:
    before, after, during = BEFORE.search(text), AFTER.search(text), IN_YEAR.search(text)
    pick = lambda m: int(next(g for g in m.groups() if g)) if m else None
    year_to = pick(before) - 1 if before else pick(during)
    year_from = pick(after) if after else None
    # "en 2015": what was in force then was published on or before 2015.
    return TemporalConstraint(year_from=year_from, year_to=year_to, current=bool(CURRENT.search(text)))


def resolve_references(query: str, history: Sequence[str]) -> tuple[str, str | None]:
    """Q10 rule: "cette loi" / "son article 5" inherit the latest reference
    named earlier in the conversation."""
    if not ANAPHORA.search(query) or find_instruments(query):
        return query, None
    for turn in reversed(history):
        references = find_instruments(turn)
        if references:
            return f"{query} ({references[-1].raw})", references[-1].raw
    return query, None


def translate_terms(text: str) -> str | None:
    """Q12 rule: replace known Arabic legal terms with their French equivalents."""
    found = [fr for ar, fr in AR_FR_GLOSSARY.items() if ar in text]
    references = [f"{r.type.replace('_', ' ')} n° {r.number}" for r in find_instruments(text)]
    references += [f"article {a.label}" for a in find_articles(text)]
    words = list(dict.fromkeys([*references, *found]))
    return " ".join(words) if words else None


def ambiguity(text: str, intent: str) -> str | None:
    """Q11: questions too vague to search usefully."""
    if GENERIC.match(text):
        return "De quel texte (numéro, date ou sujet) parlez-vous ?"
    if intent == "legal_question" and len(re.findall(r"\w+", text)) <= 2:
        return "Pouvez-vous préciser le sujet ou la situation juridique visée ?"
    return None


PROMPT = """Tu prépares la recherche dans le Journal officiel tunisien (corpus en français).
Question de l'utilisateur : {question}
Conversation récente : {history}

Réponds en JSON uniquement :
{{"standalone": "question autonome en français, références explicites",
  "rewrites": ["2 à 3 requêtes de recherche courtes en français, vocabulaire juridique"],
  "sub_questions": ["sous-questions si la question en contient plusieurs, sinon liste vide"],
  "step_back": "la question juridique plus générale qui donne le cadre",
  "hypothetical_article": "un article de loi plausible qui répondrait (2 phrases), ou vide"}}"""
PROMPT_VERSION = "query_plan/v1"


async def plan_query(
    query: str, history: Sequence[str] = (), generate: Generate | None = None, timeout: float = 8.0,
    max_searches: int = 5,
) -> QueryPlan:
    language = detect_language(query)
    intent = classify_intent(query)
    standalone, inherited = resolve_references(query, history)
    plan = QueryPlan(
        original=query, language=language, intent=intent, standalone=standalone,
        temporal=temporal_constraint(query), needs_clarification=ambiguity(query, intent),
    )
    if inherited:
        plan.notes.append(f"reference resolved from conversation: {inherited}")
    searches = [standalone]
    if language != "fr" and (translated := translate_terms(standalone)):
        searches.append(translated)
        plan.notes.append("arabic legal terms mapped to french")
    if intent in ("greeting",) or plan.needs_clarification:
        plan.searches = [] if intent == "greeting" else searches
        return plan
    if generate is not None and intent != "exact_reference":
        try:
            raw = await asyncio.wait_for(generate(PROMPT.format(question=query, history=" | ".join(history[-4:]) or "-")), timeout)
            data = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
            plan.standalone = data.get("standalone") or standalone
            searches[0] = plan.standalone
            searches += [*data.get("rewrites", []), *data.get("sub_questions", [])]
            if data.get("step_back"):
                searches.append(data["step_back"])
            if data.get("hypothetical_article"):
                plan.use_hyde = True  # Q08: only for descriptive questions, never references
                plan.notes.append("hyde:" + data["hypothetical_article"])
            plan.notes.append(f"{PROMPT_VERSION}: {len(searches)} searches")
        except (asyncio.TimeoutError, ValueError, KeyError, TypeError) as error:
            plan.notes.append(f"model rewrite skipped: {type(error).__name__}")
    plan.searches = list(dict.fromkeys(s.strip() for s in searches if s and s.strip()))[:max_searches]
    return plan


def hyde_text(plan: QueryPlan) -> str | None:
    return next((n[len("hyde:"):] for n in plan.notes if n.startswith("hyde:")), None)
