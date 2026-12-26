"""Self-improvement loop rules (roadmap Phase XII).

Signals (abstentions, unverified answers, downvotes) become knowledge
gaps; gaps become official-source candidates; a person approves each
candidate before anything is staged; staged text enters the corpus only
through a corpus release (D15/D16) and must pass the regression gate.
Nothing here writes to the index, and no web result is authoritative.
"""
import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Literal

from app.ai_engineering.agent.tools.web_search import is_official_url
from app.ai_engineering.legal_rag.corpus.references import canonical_number, find_instruments
from app.ai_engineering.legal_rag.evidence import terms
from app.ai_engineering.legal_rag.lexical import normalize_query_text
from app.ai_engineering.legal_rag.query_intelligence import detect_language
from app.ai_engineering.legal_rag.web_law import STATUTES

SIGNAL_WEIGHT = {"missing_law": 4.0, "downvote": 3.0, "abstained": 2.0, "unverified": 1.5, "low_score": 1.0, "web_needed": 1.0}
Signal = Literal["missing_law", "web_needed", "downvote", "abstained", "unverified", "low_score"]


def gap_key(question: str) -> str:
    """Rewordings of one need share a key: order-free content terms."""
    words = sorted(terms(normalize_query_text(question) or question))
    return hashlib.sha256(" ".join(words).encode()).hexdigest()[:16]


@dataclass
class Gap:
    key: str
    question: str                     # first wording seen, for people to read
    signals: dict[str, int] = field(default_factory=dict)
    examples: list[str] = field(default_factory=list)
    status: Literal["open", "searching", "resolved", "out_of_scope"] = "open"
    first_seen: str = ""
    last_seen: str = ""
    law: str = ""                     # "2018-20" when one exact statute is missing

    @property
    def priority(self) -> float:
        return sum(SIGNAL_WEIGHT[s] * n for s, n in self.signals.items())


def record_signal(gaps: dict[str, Gap], question: str, signal: Signal, now: str | None = None) -> Gap:
    now = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    key = gap_key(question)
    gap = gaps.setdefault(key, Gap(key, question, first_seen=now))
    gap.signals[signal] = gap.signals.get(signal, 0) + 1
    if question not in gap.examples and len(gap.examples) < 5:
        gap.examples.append(question)
    gap.last_seen = now
    if gap.status == "resolved":
        gap.status = "open"   # it came back: the fix did not hold
    return gap


def law_gap(gaps: dict[str, Gap], law: str, question: str, now: str | None = None) -> Gap:
    """All questions about one missing statute are the same gap."""
    now = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    gap = gaps.setdefault(f"law:{law}", Gap(f"law:{law}", question, first_seen=now, law=law))
    gap.signals["missing_law"] = gap.signals.get("missing_law", 0) + 1
    gap.last_seen = now
    return gap


def turn_signals(question: str, messages) -> list[tuple[Signal, str]]:
    """What one finished chat turn says about the index: (signal, law number or "").

    Only statutes the user named count as missing. A number the model guessed
    would fill the registry with laws that do not exist."""
    asked = {r.number for r in find_instruments(question) if "-" in r.number and r.type in STATUTES}
    present, legal, web = set(), [], False
    for message in messages:
        if message.type != "tool":
            continue
        web = web or message.name in ("search_official_sources", "web_search")
        if message.name not in ("lookup_legal_reference", "search_legal_documents"):
            continue
        try:
            evidence = json.loads(message.text)["evidence"]
        except (ValueError, KeyError, TypeError):
            continue  # a failed tool says nothing about coverage
        legal.append(bool(evidence))
        present |= {canonical_number(e["law_number"]) for e in evidence
                    if e.get("law_number") and "-" in e["law_number"]
                    and (e.get("document_type") or "").replace("-", "_").replace(" ", "_") in STATUTES}
    if not legal:
        return []
    if missing := sorted(asked - present):
        return [("missing_law", law) for law in missing]
    if not any(legal):
        return [("abstained", "")]
    return [("web_needed", "")] if web else []


def signals_from_e2e(scores: list[dict], low_score: float | None = None) -> list[tuple[str, Signal]]:
    """Phase X run results -> (question, signal). Questions come from the cases."""
    found = []
    for score in scores:
        question = score.get("question")
        if not question:
            continue
        if score.get("status") == "abstained":
            found.append((question, "abstained"))
        elif score.get("grounded") is False:
            found.append((question, "unverified"))
        elif low_score is not None and (score.get("top_score") or 0) < low_score:
            found.append((question, "low_score"))
    return found


@dataclass
class Candidate:
    """An official page that may fill a gap. Pending until a person decides."""
    gap: str
    url: str
    title: str
    snippet: str
    status: Literal["pending", "approved", "rejected", "staged"] = "pending"
    reviewer_note: str = ""
    law: str = ""
    problems: list[str] = field(default_factory=list)  # why the automatic checks refused it

    @property
    def id(self) -> str:
        return hashlib.sha256(self.url.encode()).hexdigest()[:12]


def candidates_from_search(gap: Gap, results: list[dict], known_urls: set[str]) -> list[Candidate]:
    """Only allowlisted official domains; never a URL already proposed."""
    return [
        Candidate(gap.key, r["url"], r.get("title", ""), (r.get("content") or "")[:500])
        for r in results
        if is_official_url(r.get("url", "")) and r["url"] not in known_urls
    ]


def staged_segment(candidate: Candidate, title: str, text: str, fetched_at: str) -> dict:
    """A draft for the next corpus release, clearly marked as web-ingested and
    reviewed, kept outside the JORT corpus so it can never pass as one."""
    if candidate.status != "approved":
        raise PermissionError("Only approved candidates can be staged.")
    if not is_official_url(candidate.url):
        raise PermissionError("Only official sources can be staged.")
    return {
        "id": f"web-official:{candidate.id}",
        "corpus": "web-official",
        "title": title or candidate.title,
        "text": text,
        "source_url": candidate.url,
        "fetched_at": fetched_at,
        "gap": candidate.gap,
        "review_flags": ["web_ingested", "needs_legal_review"],
        "reviewer_note": candidate.reviewer_note,
    }


def annotation_queue(feedback: list[dict], gaps: list[Gap], limit: int = 50) -> list[dict]:
    """Active learning: downvoted answers first (users told us), then the
    highest-priority open gaps. Output matches EvaluationQuestion."""
    queue, seen = [], set()
    for row in feedback:
        question = (row.get("question") or "").strip()
        if row.get("rating") == -1 and question and gap_key(question) not in seen:
            seen.add(gap_key(question))
            queue.append(_question(f"FB-{gap_key(question)}", question,
                                   f"Downvoted. User comment: {(row.get('comment') or 'none')[:300]}"))
    for gap in sorted(gaps, key=lambda g: -g.priority):
        if gap.status == "open" and gap.key not in seen:
            seen.add(gap.key)
            queue.append(_question(f"GAP-{gap.key}", gap.question, f"Knowledge gap, signals {gap.signals}."))
    return queue[:limit]


def _question(id: str, query: str, evidence: str) -> dict:
    """`expected_evidence` holds what is known so far; the annotator refines it."""
    return {"id": id, "query": query, "category": "natural_language", "expected_evidence": evidence,
            "language": "ar" if detect_language(query) == "ar" else "fr", "source": "feedback"}


def as_dict(item) -> dict:
    return asdict(item)
