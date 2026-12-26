"""Full-text index of the PDF library, in one SQLite file next to the PDFs.

`scripts/build_library.py` writes the file; the API opens it read-only.
"""
import re
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE docs (
    id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, source TEXT NOT NULL,
    lang TEXT NOT NULL, year INTEGER, title TEXT NOT NULL, pdf TEXT, url TEXT
);
CREATE TABLE entries (
    id INTEGER PRIMARY KEY, doc INTEGER NOT NULL REFERENCES docs(id),
    kind TEXT NOT NULL, page INTEGER NOT NULL, ref TEXT, title TEXT NOT NULL
);
CREATE INDEX entries_doc ON entries (doc, kind, page);
CREATE VIRTUAL TABLE fts USING fts5(title, body, tokenize = "unicode61 remove_diacritics 2");
"""
# entries.kind: a statute ("codes", "lois", "decrets") or one page of a PDF.
LAW_KINDS = ("codes", "lois", "decrets")
PAGE_SIZE = 20
# ponytail: only the best rows are grouped; totals saturate above this.
MAX_ROWS = 1000

STOP = set("a au aux d de des du en et l la le les n no nº n° ou par pour que qu sur un une the of".split())
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
REFERENCE = re.compile(r"\b(?:(19|20)?(\d{2}))-(\d{1,4})\b")


def _phrase(text: str) -> str:
    return '"' + text.replace('"', " ") + '"'


def _alternatives(token: str) -> str:
    """One search word as an FTS5 expression, tolerant of common spellings."""
    if match := REFERENCE.fullmatch(token):
        century, year, number = match.groups()
        full = f"{century or ('20' if int(year) < 50 else '19')}{year}"
        # Statutes before 2000 print "94-29"; Arabic prints "عدد 29 لسنة 1994".
        forms = [f"{full} {number}", f"{year} {number}", f"{number} لسنة {full}", f"{number} لسنة {year}"]
        return "(" + " OR ".join(map(_phrase, forms)) + ")"
    if match := re.fullmatch(r"(ال)?[اأإآ](\w+)", token):
        article, rest = match.group(1) or "", match.group(2)
        return "(" + " OR ".join(f"{_phrase(article + alef + rest)}*" for alef in "اأإآ") + ")"
    return _phrase(token) + ("*" if len(token) > 2 and not token.isdigit() else "")


def match_expression(query: str, operator: str = " AND ") -> str | None:
    text = query.translate(ARABIC_DIGITS).lower().replace("’", "'")
    text = re.sub(r"[\u2010-\u2015]", "-", text)
    text = re.sub(r"(\d)\s*/\s*(\d)", r"\1-\2", text)
    text = re.sub(r"\b(?:l|d|n|s|j|c|qu)'", " ", text)
    tokens = re.findall(r"\d+-\d+|\w+", text)
    tokens = [t for t in tokens if t not in STOP] or tokens
    return operator.join(map(_alternatives, tokens[:12])) or None


class Library:
    def __init__(self, database: Path, *, jort: Path, corpus: Path) -> None:
        self._roots = {"jort": jort.resolve(), "corpus": corpus.resolve()}
        self._uri = f"file:{database}?mode=ro&immutable=1"

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._uri, uri=True)
        connection.row_factory = sqlite3.Row
        return connection

    def search(self, query: str = "", *, kind: str | None = None, year: int | None = None,
               lang: str | None = None, page: int = 1) -> dict:
        where, values = [], []
        if kind == "jort":
            where.append("e.kind = 'page' AND d.source = 'jort'")
        elif kind == "notes":
            where.append("e.kind = 'page' AND d.source <> 'jort'")
        elif kind:
            where.append("e.kind = ?")
            values.append(kind)
        if year:
            where.append("d.year = ?")
            values.append(year)
        if lang:
            where.append("d.lang = ?")
            values.append(lang)

        connection = self._connect()
        try:
            if query.strip():
                rows = []
                for operator in (" AND ", " OR "):
                    expression = match_expression(query, operator)
                    if expression:
                        rows = self._matches(connection, expression, where, values, query)
                    if rows:
                        break
            else:
                first = "(e.kind <> 'page' OR e.page = 1)"
                rows = connection.execute(
                    "SELECT e.id, e.kind, e.page, e.ref, e.title, d.key, d.lang, d.year, d.source, "
                    "d.title AS doc_title, d.pdf IS NOT NULL AS has_pdf, '' AS excerpt "
                    f"FROM entries e JOIN docs d ON d.id = e.doc WHERE {' AND '.join([first, *where])} "
                    "ORDER BY d.year DESC, d.key DESC, e.page LIMIT ?", (*values, MAX_ROWS)).fetchall()
            items, seen = [], set()
            for row in rows:
                # A statute stands alone; pages of one PDF count once (the best one).
                key = (row["key"], row["id"] if row["kind"] != "page" else "page")
                if key not in seen:
                    seen.add(key)
                    items.append(dict(row))
            shown = items[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
            if query.strip():
                self._excerpts(connection, expression, shown)
            for item in shown:
                item["has_pdf"] = bool(item["has_pdf"])
            return {"total": len(items), "page": page, "page_size": PAGE_SIZE, "items": shown}
        finally:
            connection.close()

    @staticmethod
    def _matches(connection, expression, where, values, query) -> list[sqlite3.Row]:
        reference = REFERENCE.search(query.translate(ARABIC_DIGITS))
        suffix = f"%{reference.group(2)}-{reference.group(3)}" if reference else ""
        conditions = "".join(f" AND {w}" for w in where)
        return connection.execute(
            "SELECT e.id, e.kind, e.page, e.ref, e.title, d.key, d.lang, d.year, d.source, "
            "d.title AS doc_title, d.pdf IS NOT NULL AS has_pdf, '' AS excerpt "
            "FROM fts JOIN entries e ON e.id = fts.rowid JOIN docs d ON d.id = e.doc "
            f"WHERE fts MATCH ?{conditions} "
            # The statute itself first, then codes, other titles, and page text.
            "ORDER BY (e.ref LIKE ?) DESC, bm25(fts, 8.0, 1.0) * "
            "CASE e.kind WHEN 'codes' THEN 2.5 WHEN 'page' THEN 1.0 ELSE 1.5 END LIMIT ?",
            (expression, *values, suffix, MAX_ROWS)).fetchall()

    @staticmethod
    def _excerpts(connection, expression, items) -> None:
        """Snippets are slow on large pages, so only the shown rows get one."""
        for item in items:
            row = connection.execute(
                "SELECT snippet(fts, 1, '', '', '…', 32) FROM fts WHERE fts MATCH ? AND rowid = ?",
                (expression, item["id"])).fetchone()
            item["excerpt"] = " ".join((row[0] if row else "").split())

    def document(self, key: str) -> dict | None:
        connection = self._connect()
        try:
            doc = connection.execute("SELECT * FROM docs WHERE key = ?", (key,)).fetchone()
            if doc is None:
                return None
            laws = connection.execute(
                "SELECT kind, page, ref, title FROM entries WHERE doc = ? AND kind <> 'page' "
                "ORDER BY page, id LIMIT 300", (doc["id"],)).fetchall()
            pages = connection.execute(
                "SELECT count(*) FROM entries WHERE doc = ? AND kind = 'page'", (doc["id"],)).fetchone()[0]
            return {"key": doc["key"], "source": doc["source"], "lang": doc["lang"], "year": doc["year"],
                    "title": doc["title"], "url": doc["url"], "has_pdf": doc["pdf"] is not None,
                    "pages": pages, "laws": [dict(law) for law in laws]}
        finally:
            connection.close()

    def page_text(self, key: str, page: int) -> str | None:
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT f.body FROM docs d JOIN entries e ON e.doc = d.id AND e.kind = 'page' "
                "JOIN fts f ON f.rowid = e.id WHERE d.key = ? AND e.page = ?", (key, page)).fetchone()
            return row[0] if row else None
        finally:
            connection.close()

    def pdf_path(self, key: str) -> Path | None:
        connection = self._connect()
        try:
            row = connection.execute("SELECT pdf FROM docs WHERE key = ?", (key,)).fetchone()
        finally:
            connection.close()
        if row is None or row["pdf"] is None:
            return None
        source, _, name = row["pdf"].partition("/")
        root = self._roots[source]
        path = (root / name).resolve()
        # The path comes from our own index; still never leave the PDF folders.
        return path if path.is_relative_to(root) and path.is_file() else None
