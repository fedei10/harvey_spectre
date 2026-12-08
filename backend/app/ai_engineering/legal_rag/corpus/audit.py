"""Per-segment corpus quality checks (D01, D04, D10, D12, D13).

`audit_segment` returns issues for one record. `ArticleSequence` checks a
parent document's article numbering once all of its segments have been seen.
Severity: "error" means the text should not reach retrieval as it stands,
"warning" means it needs repair or review, "info" is worth counting.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field

from app.schemas.legal_segment import LegalSegment
from app.ai_engineering.legal_rag.corpus.references import (
    canonical_article,
    canonical_number,
    find_articles,
    find_dates,
    find_instruments,
)
from app.ai_engineering.legal_rag.corpus.structure import AR_ARTICLE_START, FR_ARTICLE_START
from app.ai_engineering.legal_rag.corpus.signals import (
    MARKDOWN_HEADING,
    TRAILING_PAGE_NUMBER,
    TextSignals,
    measure,
    normalize_line,
    ocr_quality,
    remove_transcription_notes,
    strip_markdown,
)

SEVERITIES = ("error", "warning", "info")
TERMINAL = re.compile(r"[.;:!?»)\]…؟。]\s*$")
ID_PREFIX = re.compile(r"^(?P<corpus>[^/]+)/(?P<lang>[^/]+)/(?P<year>\d{4})/(?P<issue>[^:]+):")


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str
    detail: str = ""


@dataclass
class SegmentAudit:
    segment_id: str
    ocr_score: float
    signals: TextSignals
    issues: list[Issue] = field(default_factory=list)

    @property
    def worst(self) -> str | None:
        for severity in SEVERITIES:
            if any(i.severity == severity for i in self.issues):
                return severity
        return None


def _numbers_in(text: str, year: int) -> set[str]:
    return {ref.number for ref in find_instruments(text)} | {
        canonical_number(n, year) for n in re.findall(r"n\s*[°ºo]\.?\s*(\d{2,4}\s*-\s*\d{1,5}|\d{1,5}+(?![.,]\d))", text, re.I)
    }


def audit_segment(segment: LegalSegment) -> SegmentAudit:
    text = segment.text
    signals = measure(text)
    result = SegmentAudit(segment.id, ocr_quality(signals), signals)
    add = lambda code, severity, detail="": result.issues.append(Issue(code, severity, detail))

    # D01 / D04 — content quality
    cleaned = strip_markdown(remove_transcription_notes(text)).strip(" \n|*#-")
    if not cleaned:
        add("empty_after_cleaning", "error")
    if signals.transcription_notes:
        add("transcription_notes", "warning", str(signals.transcription_notes))
    if signals.placeholder_columns:
        add("placeholder_columns", "warning", str(signals.placeholder_columns))
    if signals.table_line_ratio > 0.5 and signals.digit_ratio > 0.25:
        add("numeric_table", "warning")
    if result.ocr_score < 0.3:
        add("unreadable_text", "error", str(result.ocr_score))
    elif result.ocr_score < 0.6:
        add("low_ocr_quality", "warning", str(result.ocr_score))
    if signals.letters >= 20:
        script = signals.script
        if script in ("ar", "fr") and script != segment.text_lang:
            add("script_mismatch", "error", f"text looks {script}, labelled {segment.text_lang}")
    if len(cleaned) < 40:
        add("short_text", "info", str(len(cleaned)))

    title = segment.title or ""
    if title and normalize_line(cleaned) == normalize_line(title):
        add("title_only", "warning", "body missing: text repeats the title")
    if title and TRAILING_PAGE_NUMBER.search(title):
        add("page_number_in_title", "info", TRAILING_PAGE_NUMBER.search(title).group(1))
    last_line = text.rstrip().splitlines()[-1] if text.strip() else ""
    if MARKDOWN_HEADING.match(last_line) and segment.kind != "act":
        add("leaked_heading", "info", strip_markdown(last_line)[:80])

    # D10 — metadata consistency against the text itself
    if segment.kind == "article" and segment.article_label:
        first = strip_markdown(text.lstrip().split("\n", 1)[0]).strip()
        start = FR_ARTICLE_START.match(first) or AR_ARTICLE_START.match(first)
        if start:
            found = canonical_article(start["label"], start["suffix"])
            if found != canonical_article(segment.article_label):
                add("article_label_mismatch", "warning", f"metadata {segment.article_label!r}, text {found!r}")
    if segment.instrument_number:
        raw = segment.instrument_number.strip()
        number = canonical_number(raw, segment.year) if re.fullmatch(r"\d{1,4}(?:\s*-\s*\d{1,5})?", raw) else raw
        if title and number not in _numbers_in(title, segment.year):
            add("instrument_number_not_in_title", "warning", number)
    dates = find_dates(title) if title else []
    if dates and dates[0].year > segment.year:
        add("act_dated_after_publication", "warning", f"{dates[0]} > {segment.year}")

    # D12 — provenance coherence
    match = ID_PREFIX.match(segment.id)
    if not match:
        add("unparseable_id", "error")
    else:
        if (match["corpus"], match["lang"], int(match["year"]), match["issue"]) != (
            segment.corpus, segment.lang, segment.year, segment.issue
        ):
            add("id_metadata_mismatch", "error")
        if not segment.source_path.startswith(f"{segment.corpus}/{segment.lang}/{segment.year}/"):
            add("source_path_mismatch", "warning", segment.source_path)
    if not segment.id.startswith(segment.parent_id):
        add("id_not_under_parent", "error")
    if segment.page_range:
        first, last = segment.page_range[0], segment.page_range[-1]
        if last < first:
            add("page_range_reversed", "error")
        outside = [r.page for r in segment.source_line_ranges if not first <= r.page <= last]
        if outside:
            add("line_range_outside_pages", "warning", str(outside[:3]))
    if not segment.source_line_ranges:
        add("missing_line_ranges", "warning")

    # D13 — truncation inside one segment
    if segment.kind == "article" and len(cleaned) > 200 and not TERMINAL.search(cleaned):
        add("unterminated_article", "info")
    return result


def _label_number(label: str) -> int | None:
    found = find_articles(f"article {label}") or find_articles(f"الفصل {label}")
    value = found[0].label if found else label
    return int(value) if value.isdigit() else None


class ArticleSequence:
    """D13: collect article labels per parent document, then report gaps and
    repeats. Memory is one small set per parent; call `flush` when a parent
    is complete (the JSONL keeps a parent's segments together)."""

    def __init__(self) -> None:
        self._labels: dict[str, list[int]] = defaultdict(list)

    def add(self, segment: LegalSegment) -> None:
        if segment.kind == "article" and segment.article_label and segment.part == 1:
            number = _label_number(segment.article_label)
            if number is not None:
                self._labels[segment.parent_id].append(number)

    def flush(self, parent_id: str) -> list[Issue]:
        numbers = self._labels.pop(parent_id, [])
        if not numbers:
            return []
        issues = []
        seen = set(numbers)
        missing = [n for n in range(1, max(seen) + 1) if n not in seen]
        if missing:
            issues.append(Issue("missing_articles", "warning", str(missing[:20])))
        repeated = sorted({n for n in numbers if numbers.count(n) > 1})
        if repeated:
            issues.append(Issue("repeated_articles", "warning", str(repeated[:20])))
        return issues

    def pending(self) -> list[str]:
        return list(self._labels)
