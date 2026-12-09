"""Context engineering for answer generation (roadmap Phase IX, C01–C13).

`pack_context` turns ranked evidence into the prompt block a model reads:
token-budgeted (C01/C02), compressed to the sentences that matter
(C05–C07), ordered against "lost in the middle" (C08), each passage headed
with its legal identity (C09) and a short citation label the answer can
use and `expand_citations` maps back to chunk ids (C10).

The `search_legal_documents` tool keeps its JSON format
(`context_builder.py`); this module serves the research graph.
"""
import hashlib
import re
from dataclasses import dataclass, field
from functools import lru_cache

from app.schemas.legal_search import LegalSearchHit
from app.ai_engineering.legal_rag.evidence import terms

SENTENCE = re.compile(r"(?<=[.;:!?؟])\s+(?=[A-ZÀ-Ü«\"(\d؀-ۿ-])")
SHORT_CITATION = re.compile(r"\[S(\d+)\]")


@lru_cache(maxsize=1)
def _encoder():
    try:
        import tiktoken
        return tiktoken.get_encoding("cl100k_base")
    except Exception:  # offline without the BPE file: fall back to a ratio
        return None


def count_tokens(text: str) -> int:
    """C01: cl100k is close enough for budgeting French/Arabic across providers."""
    encoder = _encoder()
    return len(encoder.encode(text)) if encoder else max(1, len(text) // 3)


def context_budget(context_window: int, system: str, history_tokens: int, answer_reserve: int = 1500,
                   intent: str = "legal_question") -> int:
    """C02: what is left for evidence, capped by what the question needs:
    a reference lookup needs one article, a broad question several."""
    available = context_window - count_tokens(system) - history_tokens - answer_reserve
    cap = {"exact_reference": 2500, "definition": 4000, "temporal": 6000}.get(intent, 8000)
    return max(0, min(available, cap))


def legal_label(hit: LegalSearchHit) -> str:
    """C09: what a lawyer needs to judge the passage before reading it."""
    parts = []
    if hit.document_type and hit.law_number:
        parts.append(f"{hit.document_type.replace('_', ' ').capitalize()} n° {hit.law_number}")
    elif hit.title:
        parts.append(hit.title[:140])
    if hit.article_number:
        parts.append(f"article {hit.article_number}")
    parts.append(f"JORT n° {hit.jort_number} ({hit.publication_year})")
    return ", ".join(parts)


def compress(text: str, question: str, max_tokens: int) -> str:
    """C05/C06: keep the opening sentence (it names the article) and the
    sentences sharing the most question terms, in their original order."""
    if count_tokens(text) <= max_tokens:
        return text
    sentences = [s.strip() for s in SENTENCE.split(text) if s.strip()]
    wanted = terms(question)
    scored = sorted(range(1, len(sentences)), key=lambda i: -len(wanted & terms(sentences[i])))
    keep, used = {0}, count_tokens(sentences[0]) if sentences else 0
    for i in scored:
        cost = count_tokens(sentences[i])
        if used + cost > max_tokens:
            continue
        keep.add(i)
        used += cost
    return " […] ".join(sentences[i] for i in sorted(keep))


def lost_in_the_middle(items: list) -> list:
    """C08: best first, second best last, weakest in the middle."""
    front, back = items[0::2], items[1::2]
    return front + back[::-1]


@dataclass
class ContextPack:
    text: str
    citations: dict[str, str]                 # "S1" -> chunk id
    tokens: int
    dropped: list[str] = field(default_factory=list)
    strategy: str = "chunks"


def pack_context(hits: list[LegalSearchHit], question: str, budget_tokens: int,
                 per_passage_tokens: int = 700, redundancy: float = 0.8,
                 parents: dict[str, str] | None = None) -> ContextPack:
    """C13: with `parents` (parent_id -> full act text) and a budget that fits
    them, whole acts replace chunks; otherwise chunks are compressed."""
    if parents and sum(count_tokens(t) for t in parents.values()) <= budget_tokens:
        blocks, citations = [], {}
        for number, (parent, text) in enumerate(parents.items(), start=1):
            first = next((h for h in hits if h.parent_id == parent), None)
            citations[f"S{number}"] = first.chunk_id if first else parent
            label = legal_label(first) if first else parent
            blocks.append(f"[S{number}] {label}\n{text}")
        text = "\n\n".join(blocks)
        return ContextPack(text, citations, count_tokens(text), strategy="parents")

    chosen: list[tuple[LegalSearchHit, str]] = []
    dropped, used = [], 0
    seen_terms: list[set[str]] = []
    for hit in hits:
        passage = compress(hit.original_text, question, per_passage_tokens)
        words = terms(passage)
        # C07: a passage mostly contained in an earlier one adds nothing.
        if any(len(words & earlier) / (len(words) or 1) >= redundancy for earlier in seen_terms):
            dropped.append(hit.chunk_id)
            continue
        cost = count_tokens(passage) + 20
        if used + cost > budget_tokens:
            dropped.append(hit.chunk_id)
            continue
        chosen.append((hit, passage))
        seen_terms.append(words)
        used += cost
    ordered = lost_in_the_middle(chosen)
    citations = {f"S{i}": hit.chunk_id for i, (hit, _) in enumerate(ordered, start=1)}
    text = "\n\n".join(f"[S{i}] {legal_label(hit)}\n{passage}" for i, (hit, passage) in enumerate(ordered, start=1))
    return ContextPack(text, citations, count_tokens(text), dropped)


def expand_citations(answer: str, citations: dict[str, str]) -> str:
    """C10: the model cites [S2]; readers and the verifier need the chunk id."""
    return SHORT_CITATION.sub(lambda m: f"[{citations.get('S' + m.group(1), 'S' + m.group(1))}]", answer)


# C11: one answer shape for every question; the frontend renders markdown.
ANSWER_SECTIONS = ("Réponse courte", "Explication", "Textes applicables", "Limites")

# C12: prompts are versioned; the version is recorded in each research trace.
PROMPTS = {
    "answer/v2": """Tu es un assistant juridique tunisien. Réponds en {language}, uniquement à partir des
extraits numérotés ci-dessous. Après chaque affirmation, cite l'extrait entre crochets : [S1], [S2]…
Structure la réponse avec ces titres markdown : ## Réponse courte, ## Explication, ## Textes applicables, ## Limites.
Dans « Limites », rappelle que les textes peuvent avoir été modifiés ou abrogés et ce que les extraits ne couvrent pas.
Si les extraits ne permettent pas de répondre, dis-le en une phrase et n'invente rien.
Remarques du vérificateur sur la version précédente : {feedback}

Question : {question}

Extraits :
{context}""",
}


def prompt_version(name: str) -> str:
    return f"{name}#{hashlib.sha256(PROMPTS[name].encode()).hexdigest()[:8]}"
