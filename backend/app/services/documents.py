"""Text of a document the user attaches. The file itself is never stored."""
import io
import re
import threading
import zipfile
from xml.etree import ElementTree

import pymupdf

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PAGES = 60
MAX_XML_BYTES = 20 * 1024 * 1024
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

_mupdf = threading.Lock()  # PyMuPDF does not support threads


class UnreadableDocument(ValueError):
    """Carries a stable code; the interface words it."""


def _pdf(data: bytes, limit: int) -> str:
    pages, size = [], 0
    with _mupdf, pymupdf.open(stream=data, filetype="pdf") as document:
        for number in range(min(MAX_PAGES, document.page_count)):
            pages.append(document[number].get_text())
            size += len(pages[-1])
            if size > limit:
                break
    return "\n\n".join(pages)


def _docx(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        with archive.open("word/document.xml") as part:
            xml = part.read(MAX_XML_BYTES + 1)  # bounded: the size in the header can lie
    if len(xml) > MAX_XML_BYTES or b"<!DOCTYPE" in xml:
        raise ValueError("Refused document.xml")
    return "\n".join("".join(node.text or "" for node in paragraph.iter(f"{WORD}t"))
                     for paragraph in ElementTree.fromstring(xml).iter(f"{WORD}p"))


def extract_text(data: bytes, limit: int) -> tuple[str, bool]:
    """The text and whether it was cut at `limit` characters."""
    if len(data) > MAX_FILE_BYTES:
        raise UnreadableDocument("too_large")
    try:
        if data.startswith(b"%PDF"):
            text = _pdf(data, limit)
        elif data.startswith(b"PK"):
            text = _docx(data)
        else:
            text = data.decode("utf-8")
            if "\0" in text:
                raise ValueError("Binary file")
    except Exception as exc:  # malformed files raise many library-specific errors
        raise UnreadableDocument("unsupported") from exc
    text = re.sub(r"\n{3,}", "\n\n", text.replace("\0", "")).strip()
    if len(text) < 40:  # a scan has no text layer
        raise UnreadableDocument("no_text")
    return text[:limit], len(text) > limit
