"""Running header and footer removal (D05).

Page breaks leave publication furniture inside segments: the JORT running
title with its date, the issue number, the page number. Measured on the
corpus (1 in 20 journal-officiel records): "N° 12" alone on a line 1,800×,
bare page numbers ~400×, "JOURNAL OFFICIEL DE LA REPUBLIQUE TUNISIENNE —
12 Décembre 1957" ~150×.

A learned "recurring line" detector was tried first and rejected: in the
annonces-légales corpus the recurring lines are section headings and
standard clauses ("Capital social : … dinars"), which are content.
"""
import re

from app.ai_engineering.legal_rag.corpus.signals import strip_markdown

FURNITURE = re.compile(
    r"^(?:"
    r"\d{0,4}\s*journal\s+officiel\s+de\s+la\s+r[ée]publique\s+tunisienne\s*[—–-]+\s*[\d\s-]*\w+\s+\d{4}\s*\d{0,4}"
    r"|\d{0,4}\s*الرائد\s+الرسمي\s+للجمهورية\s+التونسية\s*[—–-]+.*\d{4}\s*\d{0,4}"
    r"|n\s*°\s*\d{1,4}\.?"
    r"|عدد\s*\d{1,4}"
    r"|(?:page|صفحة)\s*\d{1,4}"
    r"|\d{1,4}"
    r")$",
    re.IGNORECASE,
)


def is_page_furniture(line: str) -> bool:
    return bool(FURNITURE.match(strip_markdown(line).strip(" *_|")))


def strip_page_furniture(text: str) -> tuple[str, int]:
    """Text without furniture lines, and how many lines were removed."""
    kept = [line for line in text.splitlines() if not is_page_furniture(line)]
    return "\n".join(kept), len(text.splitlines()) - len(kept)
