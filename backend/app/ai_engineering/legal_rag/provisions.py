"""Article identities and change evidence. Every candidate is unverified by default."""
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
import re

from app.ai_engineering.legal_rag.code_status import canonical
from app.ai_engineering.legal_rag.code_names import find_codes
from app.ai_engineering.legal_rag.corpus.references import find_articles, find_dates


CODE_IDS = {
    "code de commerce": "commerce",
    "code du travail": "travail",
    "code des societes commerciales": "societes_commerciales",
}


def provision_refs(codes, labels) -> set[str]:
    return {f"{CODE_IDS[c]}:{canonical(a)}" for c in codes if c in CODE_IDS for a in labels}


def question_refs(question: str) -> set[str]:
    return provision_refs(find_codes(question), [a.label for a in find_articles(question)])


def question_date(question: str) -> date | None:
    """Extract an explicit fact date. A year alone cannot resolve a mid-year change."""
    match = re.search(r"\b(?:au|le|en date du|avant le|depuis le)\s+(\d{4}-\d{2}-\d{2})\b", question, re.I)
    if match and "avant" not in question.casefold():
        try:
            return date.fromisoformat(match[1])
        except ValueError:
            return None
    dates = find_dates(question)
    if len(dates) == 1 and not re.search(r"\b(?:avant|après|loi|décret)\b", question, re.I):
        return dates[0]
    if re.search(r"\b(?:19|20)\d\d\b|\b(?:avant|après|anciennement)\b", question, re.I):
        return None
    return date.today()


def build_links(changes, acts, reviews):
    """Attach the instruction and any separate article body in the same act.

    Review IDs bind to the text of both passages. A changed source or an
    unmatched approval is an error, so old reviews cannot silently migrate.
    """
    records, headings = {}, defaultdict(list)
    for act in acts:
        for index, row in enumerate(act):
            records[row["id"]] = (row, index)
            label = canonical(row.get("article_label") or "")
            if label and row["part"] == 1:
                headings[row["parent_id"], label].append((index, row))
    links, sheet, consumed = defaultdict(list), [], set()
    for change in changes:
        if not change.certain:
            continue
        source, start = records[change.evidence]
        ref = f"{change.code}:{change.article}"
        bodies = []
        if change.kind in ("added", "replaced", "amended"):
            for position, row in headings[source["parent_id"], change.article]:
                if position <= start:
                    continue
                # Avoid confusing an amending act's own numbered articles with the code.
                if ("-" in change.article or " " in change.article or
                        re.search(r"\(\s*nouve(?:au|lle)\s*\)", row["text"][:75], re.I)):
                    bodies.append(row)
        material = [ref, change.kind, change.sentence,
                    [(r["id"], r["text"]) for r in [source, *bodies]]]
        review_id = sha256(json.dumps(material, ensure_ascii=False).encode()).hexdigest()
        review = reviews.get(review_id, {})
        decision = review.get("decision", "").strip()
        sheet.append(dict(review_id=review_id, ref=ref, kind=change.kind, instruction=source["id"],
                          body=" ".join(r["id"] for r in bodies), sentence=change.sentence,
                          decision=decision, reviewer=review.get("reviewer", ""),
                          effective_from=review.get("effective_from", ""), effective_until=review.get("effective_until", "")))
        metadata = dict(ref=ref, kind=change.kind, evidence=change.evidence)
        if decision:
            if decision not in ("approved", "rejected") or not review.get("reviewer", "").strip():
                raise ValueError(f"Invalid decision or missing reviewer for {ref}")
            consumed.add(review_id)
            if decision == "rejected":
                continue
            # A bounded review window is mandatory. No implicit open-ended validity.
            begin = date.fromisoformat(review["effective_from"])
            end = date.fromisoformat(review["effective_until"])
            if begin >= end or len(bodies) > 1:
                raise ValueError(f"Invalid review interval or ambiguous body for {ref}")
            metadata.update(effective_from=begin.isoformat(), effective_until=end.isoformat())
        links[change.evidence].append(dict(metadata, role="instruction"))
        for row in bodies:
            links[row["id"]].append(dict(metadata, role="body"))
    if set(reviews) != consumed:
        raise ValueError("Unmatched review. Check the candidate text and review ID.")
    return links, sheet


def link_originals(links, originals):
    """Mark historical passages so free-text search can follow the same evidence."""
    affected = {link["ref"] for entries in links.values() for link in entries}
    for code, articles in originals.items():
        for article, ids in articles.items():
            ref = f"{code}:{article}"
            if ref in affected:
                for key in ids:
                    links.setdefault(key, []).append(dict(ref=ref, role="original", kind="historical", evidence=key))


def _matches(hit, refs):
    return [link for link in hit.provision_links if link["ref"] in refs]


def _state(link, when):
    if link["role"] == "original":
        return "historical"
    if "effective_from" not in link:
        return "unverified"
    if when and link["effective_from"] <= when.isoformat() < link["effective_until"]:
        return "reviewed"
    return "unresolved"


def order_history(hits, refs, when):
    """Present both the change and the historical text. Never filter on inferred dates."""
    if not refs or not any(_matches(hit, refs) for hit in hits):
        return hits

    def priority(hit):
        links = _matches(hit, refs)
        if not links:
            return (2, 0, 0)
        if all(link["role"] == "original" for link in links):
            return (2, -hit.publication_year, 0)
        reviewed = any(_state(link, when) == "reviewed" for link in links)
        return (0 if reviewed else 1, -hit.publication_year, int(links[0]["role"] != "body"))

    return sorted(hits, key=priority)


def history_notes(hits, refs, when):
    """Internal, per-turn guidance. Never alter the text of a citation."""
    notes = []
    for ref in sorted(refs):
        pairs = [(h, link) for h in hits for link in _matches(h, {ref})]
        if not pairs:
            continue
        reviewed = {l["evidence"] for _, l in pairs if _state(l, when) == "reviewed"}
        pending = any(_state(l, when) == "unverified" for _, l in pairs)
        if not when or pending or len(reviewed) != 1:
            notes.append(f"{ref} applicability unresolved. Do not assert current or historical validity.")
        for hit, link in pairs:
            notes.append(f"{hit.chunk_id} {ref} {link['role']} {link['kind']} {_state(link, when)}")
    return "\n".join(notes)
