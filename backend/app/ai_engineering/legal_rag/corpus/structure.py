"""Article boundaries, document hierarchy and parent-child chunking (D06–D08).

`split_articles` turns an act's text into its preamble and articles, each
carrying the heading path above it (Livre > Titre > Chapitre > Section).
`chunk_article` splits a long article on paragraph, then sentence, bounds
without ever mixing two articles, so every chunk keeps its article identity.
"""
import re
from dataclasses import dataclass

from app.ai_engineering.legal_rag.corpus.references import canonical_article
from app.ai_engineering.legal_rag.corpus.signals import strip_markdown

LEVELS = ("livre", "titre", "chapitre", "section", "sous-section", "paragraphe")
AR_LEVELS = {"الكتاب": "livre", "العنوان": "titre", "الباب": "chapitre", "القسم": "section", "الفرع": "sous-section", "الفقرة": "paragraphe"}
NUMBERING = r"(?:premier|première|unique|[IVXLC]+|\d+(?:er|e|ème)?)"

FR_HEADING = re.compile(
    rf"^\s*(?P<level>livre|titre|chapitre|section|sous-section|paragraphe)\s+(?P<num>{NUMBERING})\b\s*[-—.:]?\s*(?P<name>.*)$",
    re.IGNORECASE,
)
AR_HEADING = re.compile(
    r"^\s*(?P<level>" + "|".join(AR_LEVELS) + r")\s+(?P<num>\S+)\s*[-—.:]?\s*(?P<name>.*)$"
)
FR_ARTICLE_START = re.compile(
    r"^\s*(?:art(?:icle)?\.?)\s*(?P<label>premier|1er|unique|\d{1,4})(?:\s*(?P<suffix>bis|ter|quater))?"
    r"\s*(?:\.|—|–|-|:)\s*",
    re.IGNORECASE,
)
AR_ARTICLE_START = re.compile(
    r"^\s*الفصل\s+(?P<label>\d{1,4}|الأول|الاول|الثاني|الثالث|الرابع|الخامس|الوحيد)(?:\s+(?P<suffix>مكرر))?\s*[-—.:]\s*"
)
SENTENCE_END = re.compile(r"(?<=[.;:!?؟])\s+")


@dataclass(frozen=True)
class Block:
    label: str | None        # None for the preamble (title, visas, considérants)
    path: tuple[str, ...]    # ("Titre II — Des contrats", "Chapitre 1"), outermost first
    text: str
    start: int               # character offsets in the source text
    end: int


@dataclass(frozen=True)
class Chunk:
    article: str | None
    part: int
    parts: int
    context: str             # "Titre II > Chapitre 1 > Article 5": prepend when embedding
    text: str
    start: int
    end: int


def _heading(line: str):
    bare = strip_markdown(line).strip()
    match = FR_HEADING.match(bare) or AR_HEADING.match(bare)
    if not match:
        return None
    level = AR_LEVELS.get(match["level"], match["level"].casefold())
    name = match["name"].strip()
    title = f"{match['level'].strip().capitalize()} {match['num']}" + (f" — {name}" if name else "")
    return level, title


def split_articles(text: str) -> list[Block]:
    blocks: list[Block] = []
    path: dict[str, str] = {}
    label: str | None = None
    current_path: tuple[str, ...] = ()
    start = 0
    offset = 0
    buffer: list[str] = []

    def close(end: int) -> None:
        body = "\n".join(buffer).strip()
        if body:
            blocks.append(Block(label, current_path, body, start, end))

    for line in text.splitlines(keepends=True):
        bare = strip_markdown(line).strip()
        heading = _heading(line)
        article = FR_ARTICLE_START.match(bare) or AR_ARTICLE_START.match(bare)
        if heading:
            level, title = heading
            depth = LEVELS.index(level)
            for deeper in LEVELS[depth:]:
                path.pop(deeper, None)
            path[level] = title
        elif article:
            close(offset)
            buffer = []
            start = offset
            label = canonical_article(article["label"], article["suffix"])
            current_path = tuple(path[level] for level in LEVELS if level in path)
        buffer.append(line.rstrip("\n"))
        offset += len(line)
    close(offset)
    return blocks


def chunk_article(block: Block, max_chars: int = 1500, overlap: int = 150) -> list[Chunk]:
    context = " > ".join([*block.path, f"Article {block.label}" if block.label else "Préambule"])
    if len(block.text) <= max_chars:
        return [Chunk(block.label, 1, 1, context, block.text, block.start, block.end)]

    pieces: list[str] = []
    for paragraph in re.split(r"\n\s*\n", block.text):
        if len(paragraph) <= max_chars:
            pieces.append(paragraph)
            continue
        sentence_run = ""
        for sentence in SENTENCE_END.split(paragraph):
            if sentence_run and len(sentence_run) + len(sentence) + 1 > max_chars:
                pieces.append(sentence_run)
                sentence_run = ""
            # A single sentence longer than the budget is cut hard; rare in law.
            while len(sentence) > max_chars:
                pieces.append(sentence[:max_chars])
                sentence = sentence[max_chars:]
            sentence_run = f"{sentence_run} {sentence}".strip()
        if sentence_run:
            pieces.append(sentence_run)

    texts: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) + 2 > max_chars:
            texts.append(current)
            # Carry the tail of the previous chunk so a split sentence keeps context.
            tail = current[-overlap:].split(" ", 1)[-1] if overlap else ""
            current = tail if len(tail) + len(piece) + 2 <= max_chars else ""
        current = f"{current}\n\n{piece}".strip() if current else piece
    if current:
        texts.append(current)

    chunks = []
    # ponytail: offsets are approximate once overlap is carried; use them to locate, not to slice.
    cursor = block.start
    for index, chunk_text in enumerate(texts, start=1):
        chunks.append(Chunk(block.label, index, len(texts), context, chunk_text, cursor, cursor + len(chunk_text)))
        cursor += len(chunk_text)
    return chunks
