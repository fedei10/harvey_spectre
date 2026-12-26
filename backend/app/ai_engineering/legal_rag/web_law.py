"""Turn an official online copy of one law into index-ready segments.

The checks establish that the text is the law we were looking for and that it
is complete enough to split into articles. They say nothing about whether the
law is still in force, and a person still approves each text.
"""
import hashlib
import re

from app.ai_engineering.legal_rag.corpus.references import canonical_article, find_instruments
from app.ai_engineering.legal_rag.ingestion_policy import is_arabic_dominant
from app.schemas.legal_segment import LegalSegment, SourceLineRange

STATUTES = {"loi": "loi", "loi_organique": "loi organique", "decret_loi": "decret-loi"}
HEADING = re.compile(
    r"^\W*art(?:icle|\.)?\s*(?P<label>premier|1er|\d{1,3})(?:\s*(?P<suffix>bis|ter|quater|quinquies|sexies))?"
    r"\s*(?:\(\d+\)\s*)?(?:[.:–—-]|$)", re.I)
MAX_TEXT = 5_500
# A PDF line break is a paragraph only after punctuation or before a list item.
WRAPPED = re.compile(r"(?<![.:;])\n(?!\s*(?:\d+|[a-z])\s*[-)])")


FURNITURE = re.compile(r"^\W*(?:N°\s*\d+|Page\s+\d+|Journal Officiel de la République Tunisienne\b.*\d{4})\W*$", re.I)
SPLIT_HEADING = re.compile(r"^(\W*art(?:icle|\.))\s*\n\s*(\d{1,3}\s*[.:–—-])", re.I | re.M)


def extract_law(text: str, law: str) -> str:
    """Cut one law out of a gazette file that also prints others.

    It runs from its own title, followed by the promulgation formula, to its
    signature. A file without that layout is returned whole."""
    text = "\n".join(line for line in text.splitlines() if not FURNITURE.match(line))
    text = SPLIT_HEADING.sub(r"\1 \2", text)
    for title in re.finditer(r"^\W*(?:Loi|Décret-loi)\b.*$", text, re.M):
        head = text[title.start():title.start() + 800]
        named = find_instruments(" ".join(head.split()))
        if named and named[0].number == law and named[0].type in STATUTES and "au nom du peuple" in head.casefold():
            signed = re.compile(r"^\W*Tunis,? le \d.*$", re.M).search(text, title.end())
            return text[title.start():signed.end() if signed else None]
    return text


def split_articles(text: str) -> list[tuple[str, int, str]]:
    """(label, first line, text). A heading must continue the numbering, so an article
    quoted at the start of a line does not open a new one. One number may be skipped
    when it has no heading anywhere: gazettes do print such errors."""
    articles, expected = [], 1
    headed = {int(canonical_article(m["label"]).split()[0]) for m in map(HEADING.match, text.splitlines()) if m}
    for number, line in enumerate(text.splitlines(), 1):
        match = HEADING.match(line)
        if match:
            label = canonical_article(match["label"], match["suffix"])
            base = int(label.split()[0])
            skips_one = articles and base == expected + 1 and expected not in headed
            if base == expected or skips_one or (match["suffix"] and base == expected - 1):
                articles.append((label, number, [line]))
                expected = base + 1
                continue
        if articles:
            articles[-1][2].append(line)
    return [(label, number, "\n".join(lines).strip()) for label, number, lines in articles]


def unprinted_articles(text: str) -> list[int]:
    """Numbers with no heading. Their text, if any, stays in the article before."""
    numbers = {int(label.split()[0]) for label, _, _ in split_articles(text)}
    return sorted(set(range(1, max(numbers, default=0))) - numbers)


def own_reference(text: str):
    """The statute this text is: the first one named, before its first article."""
    head = re.split(r"\n\W*art(?:icle|\.)\s*(?:premier|1er|1)\b", text, maxsplit=1, flags=re.I)[0][:3_000]
    return next((r for r in find_instruments(" ".join(head.split())) if r.type in STATUTES and "-" in r.number), None)


def check_law(text: str, law: str) -> list[str]:
    """Reasons to refuse the text as the French version of `law` ("2018-20"). Empty means it passed."""
    if is_arabic_dominant(text):
        return ["le texte est en arabe"]
    problems = []
    own = own_reference(text)
    if own is None or own.number != law:
        problems.append(f"le texte commence par {own.raw if own else 'aucune loi identifiable'}, pas par la loi {law}")
    articles = split_articles(text)
    if not articles:
        problems.append("aucun article reconnu")
    # A missing heading leaves two articles merged under one number.
    merged = [label for label, _, body in articles
              if re.search(rf"^\W*art(?:icle|\.)?\s*{int(label.split()[0]) + 3}\s*[.:–—-]", body, re.I | re.M)]
    if len(missing := unprinted_articles(text)) > 1:
        problems.append(f"articles sans titre : {missing}")
    if merged:
        problems.append(f"numérotation interrompue après l'article {merged[0]}")
    return problems


def law_segments(text: str, law: str, url: str, fetched_at: str) -> list[LegalSegment]:
    if problems := check_law(text, law):
        raise ValueError("; ".join(problems))
    own = own_reference(text)
    flat = " ".join(text.split())
    title = re.split(r"\s+(?:\(\d\)|au nom du peuple|l['’]assembl[ée]e|le pr[ée]sident)", flat[flat.index(own.raw):][:400], flags=re.I)[0]
    parent = f"web-official/fr/{law}-{hashlib.sha256(url.encode()).hexdigest()[:8]}:L1"
    segments = []
    for label, line, body in split_articles(text):
        body = WRAPPED.sub(" ", body)
        parts = [body[i:i + MAX_TEXT] for i in range(0, len(body), MAX_TEXT)]
        for part, chunk in enumerate(parts, 1):
            segments.append(LegalSegment(
                id=f"{parent}:article:L{line}:{part}", parent_id=parent, part=part,
                corpus="web-official", kind="article", lang="fr", text_lang="fr",
                # The number as gazettes print it, so exact lookups match.
                instrument_number=law[2:] if law.startswith("19") else law, instrument_type=STATUTES[own.type],
                year=int(law[:4]), issue="copie officielle en ligne", source_path=url,
                page_range=[], source_line_ranges=[SourceLineRange(page=0, start_line=line, end_line=line)],
                title=title.strip(" ,;"), article_label="premier" if label == "1" else label, text=chunk,
                source_url=url, fetched_at=fetched_at,
            ))
    return segments
