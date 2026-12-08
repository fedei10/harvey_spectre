"""Text signals shared by the auditor, the cleaner and the classifier (D04).

Every function is cheap and deterministic so it can run over the whole
corpus in one streaming pass.
"""
import re
import unicodedata
from dataclasses import dataclass

ARABIC = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")
LATIN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿŒœ]")

# Notes the OCR / transcription model wrote about the page instead of its text.
# Every pattern comes from records seen in segments_fr_clean.jsonl.
TRANSCRIPTION_NOTES = re.compile(
    r"\*{0,2}\(?\s*(?:"
    r"top (?:half|section|part)|bottom (?:half|section|part)|left column|right column"
    r"|second column of the same block|continuing rows|continued from|"
    r"no page number is printed|page number|this page (?:is|contains)|"
    r"illegible|unreadable|\[image\]|stamp|signature block|header and title"
    r")\b[^\n]*",
    re.IGNORECASE,
)
PLACEHOLDER_COLUMNS = re.compile(r"\|\s*(?:Row|Col(?:umn)?\s*[A-Z0-9]+)\s*\|", re.IGNORECASE)
MARKDOWN_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE)
MARKDOWN_EMPHASIS = re.compile(r"(\*{1,3}|_{2,3})(?=\S)(.+?)(?<=\S)\1")
TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$", re.MULTILINE)
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$", re.MULTILINE)
REPEATED_CHAR = re.compile(r"(.)\1{7,}")
TRAILING_PAGE_NUMBER = re.compile(r"[.)»]\s+(\d{1,4})\s*$")
LETTER = re.compile(r"[^\W\d_]")
DIGIT = re.compile(r"\d")
WORD = re.compile(r"\w+")
WHITESPACE = re.compile(r"\s")
DEBRIS = re.compile(r"[\ufffd\ue000-\uf8ff\ud800-\udfff]")


@dataclass(frozen=True)
class TextSignals:
    length: int
    letters: int
    arabic_ratio: float     # Arabic letters / all letters
    latin_ratio: float
    letter_ratio: float     # letters / non-space characters
    digit_ratio: float      # digits / non-space characters
    table_line_ratio: float # markdown table lines / non-empty lines
    transcription_notes: int
    placeholder_columns: int
    repeated_runs: int
    replacement_chars: int  # U+FFFD and other decoding debris
    mean_word_length: float

    @property
    def script(self) -> str:
        """Same rule as `detect_script`, from the stored ratios."""
        if not self.letters:
            return "none"
        return "ar" if self.arabic_ratio >= 0.7 else "fr" if self.latin_ratio >= 0.7 else "mixed"


def script_counts(text: str) -> tuple[int, int, int]:
    """(Arabic letters, Latin letters, all letters), counted with regexes (C speed)."""
    return len(ARABIC.findall(text)), len(LATIN.findall(text)), len(LETTER.findall(text))


def detect_script(text: str, counts: tuple[int, int, int] | None = None) -> str:
    """'ar', 'fr' (Latin script), 'mixed' or 'none' from letter counts."""
    arabic, latin, letters = counts or script_counts(text)
    if letters == 0:
        return "none"
    if arabic / letters >= 0.7:
        return "ar"
    if latin / letters >= 0.7:
        return "fr"
    return "mixed"


def measure(text: str) -> TextSignals:
    visible = len(text) - len(WHITESPACE.findall(text)) or 1
    arabic, latin, letters = script_counts(text)
    lines = [line for line in text.splitlines() if line.strip()]
    table_lines = sum(1 for line in lines if TABLE_ROW.match(line) or TABLE_RULE.match(line))
    words = WORD.findall(text)
    return TextSignals(
        length=len(text),
        letters=letters,
        arabic_ratio=arabic / letters if letters else 0.0,
        latin_ratio=latin / letters if letters else 0.0,
        letter_ratio=letters / visible,
        digit_ratio=len(DIGIT.findall(text)) / visible,
        table_line_ratio=table_lines / len(lines) if lines else 0.0,
        transcription_notes=len(TRANSCRIPTION_NOTES.findall(text)),
        placeholder_columns=len(PLACEHOLDER_COLUMNS.findall(text)),
        repeated_runs=len(REPEATED_CHAR.findall(text)),
        replacement_chars=len(DEBRIS.findall(text)),
        mean_word_length=sum(map(len, words)) / len(words) if words else 0.0,
    )


def ocr_quality(signals: TextSignals) -> float:
    """0 (unusable) … 1 (clean prose). A transparent heuristic, not a model:
    calibrate its thresholds on the D02 verified sample before relying on it.
    """
    score = 1.0
    if signals.letter_ratio < 0.5:
        score -= 0.4 * (0.5 - signals.letter_ratio) / 0.5
    if signals.table_line_ratio > 0.5:
        score -= 0.3
    score -= min(0.3, 0.1 * (signals.transcription_notes + signals.placeholder_columns))
    score -= min(0.2, 0.05 * signals.repeated_runs)
    score -= min(0.3, 0.02 * signals.replacement_chars)
    if signals.mean_word_length and not 2.5 <= signals.mean_word_length <= 12:
        score -= 0.2
    return round(max(0.0, score), 3)


def strip_markdown(text: str) -> str:
    """Drop markdown decoration while keeping the words it decorates."""
    text = MARKDOWN_HEADING.sub("", text)
    text = MARKDOWN_EMPHASIS.sub(r"\2", text)
    return text


def remove_transcription_notes(text: str) -> str:
    """Delete lines that only narrate the page layout ("**Top half**")."""
    kept = []
    for line in text.splitlines():
        bare = strip_markdown(line).strip(" *_()[]|:")
        if bare and TRANSCRIPTION_NOTES.fullmatch(bare):
            continue
        kept.append(line)
    return "\n".join(kept)


def normalize_line(line: str) -> str:
    """Comparison key for repeated-line detection: no markdown, digits or case."""
    line = strip_markdown(line)
    line = unicodedata.normalize("NFKC", line).casefold()
    line = re.sub(r"\d+", "#", line)
    return " ".join(re.findall(r"\w+|#", line))
