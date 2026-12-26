"""Build the PDF library's search index (dataset2/derived/library/library.sqlite).

Reads the JORT PDFs, their Markdown transcriptions, the published statutes of a
corpus version and the PDFs listed in tunisian_legal_corpus/manifest.jsonl.
Safe to repeat: the finished file replaces the previous one.

    PYTHONPATH=. venv/bin/python -m scripts.build_library --segments ../dataset2/segments_fr_clean.v10.jsonl
"""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.infrastructure.library import SCHEMA

ROOT = Path(__file__).resolve().parents[2]
PAGE = re.compile(r"<!--\s*page:(\d+)\s*-->")
ARABIC = re.compile(r"[\u0600-\u06ff]")
CODE = re.compile(r"\bpromulgation d[ue]s? (?:la |l['’])?(?:nouveau )?code|\bpromulguant le code|^code\b|^constitution\b", re.I)
LAW = re.compile(r"(?:d[ée]cret[- ])?lois?\b", re.I)
ENACTS = re.compile(r"(?:d[ée]cret|lois?\b|code\b|constitution\b)", re.I)
AMENDS = re.compile(r"modifi|compl[ée]t|abroge", re.I)
CMF_NAME = re.compile(r"(loi|dec|arr|reg)[ _]?(\d{4})[ _-](\d+)\b.*", re.I)
CMF_KIND = {"loi": "Loi", "dec": "Décret", "arr": "Arrêté", "reg": "Règlement"}


def split_pages(markdown: str) -> list[tuple[int, str]]:
    parts = PAGE.split(markdown)
    if len(parts) == 1:
        return [(1, markdown)]
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts), 2)]


def law_kind(record: dict) -> str:
    title = record["title"]
    if CODE.search(title) and ENACTS.match(title) and not AMENDS.search(title):
        return "codes"
    kind = record.get("instrument_type") or ""
    return "lois" if "loi" in kind or LAW.match(record["title"]) else "decrets"


def note_title(record: dict) -> str:
    title = re.sub(r"\s+", " ", record.get("title") or "").strip()
    title = re.sub(r"^(?:(?:\d{2}/\d{2}/\d{4}|\d{2,3}_\d{4})\s+)+", "", title)
    title = re.sub(r"\s+\d{2,3}_\d{4}$", "", title)
    if match := CMF_NAME.fullmatch(title):
        return f"{CMF_KIND[match[1].lower()]} n° {match[2]}-{match[3]}"
    return title or Path(record["local_path"]).stem.replace("_", " ")


def pdf_pages(path: Path) -> list[str]:
    try:
        done = subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", str(path), "-"],
                              capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        return []
    return done.stdout.decode("utf-8", "replace").split("\f")[:-1]


class Writer:
    def __init__(self, path: Path) -> None:
        self.db = sqlite3.connect(path)
        self.db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SCHEMA)

    def doc(self, key, source, lang, year, title, pdf, url=None) -> int:
        return self.db.execute(
            "INSERT INTO docs (key, source, lang, year, title, pdf, url) VALUES (?,?,?,?,?,?,?)",
            (key, source, lang, year, title, pdf, url)).lastrowid

    def entry(self, doc, kind, page, title, body="", ref=None) -> None:
        row = self.db.execute("INSERT INTO entries (doc, kind, page, ref, title) VALUES (?,?,?,?,?)",
                              (doc, kind, page, ref, title)).lastrowid
        self.db.execute("INSERT INTO fts (rowid, title, body) VALUES (?,?,?)", (row, title, body))


def add_gazettes(out: Writer, pdfs: Path, markdown: Path) -> dict[str, int]:
    """One document per JORT issue; returns {"fr/1994/015": doc id}."""
    issues: dict[str, int] = {}
    keys = {p.relative_to(root).with_suffix("").as_posix()
            for root, suffix in ((pdfs, "pdf"), (markdown, "md")) for p in root.glob(f"*/*/*.{suffix}")}
    for key in sorted(keys):
        lang, year, issue = key.split("/")
        if lang not in ("fr", "ar") or not year.isdigit():
            continue
        number = issue.lstrip("0") or issue
        title = (f"الرائد الرسمي عدد {number} لسنة {year} (JORT)" if lang == "ar"
                 else f"Journal officiel (JORT) n° {number} de {year}")
        pdf = f"jort/journal-officiel/{key}.pdf" if (pdfs / f"{key}.pdf").is_file() else None
        doc = issues[key] = out.doc(f"jort-{lang}-{year}-{issue}", "jort", lang, int(year), title, pdf)
        source = markdown / f"{key}.md"
        pages = split_pages(source.read_text("utf-8", "replace")) if source.is_file() else []
        for page, body in pages or [(1, "")]:
            out.entry(doc, "page", page, title, body, ref=number)
    return issues


def add_statutes(out: Writer, segments: Path, issues: dict[str, int]) -> int:
    """One entry per statute. An issue prints most of them twice, in its table
    of contents and in full; the later page is the text itself."""
    statutes: dict[tuple, tuple] = {}
    with segments.open(encoding="utf-8") as lines:
        for line in lines:
            if '"corpus": "journal-officiel"' not in line:
                continue
            record = json.loads(line)
            title = re.sub(r"\s+", " ", record.get("title") or "").strip()
            # "- Loi n°…" and "| Loi n°… |" are lists that mention a statute.
            if not title or title[0] in "-|•*" or "|" in title or record.get("is_annex"):
                continue
            doc = issues.get(record["source_path"].removeprefix("journal-officiel/").removesuffix(".md"))
            if doc is None:
                continue
            title = re.sub(r"\s*\(\d\)\.?$", "", title)
            page, ref = (record.get("page_range") or [1])[0], record.get("instrument_number")
            kind = law_kind({**record, "title": title})
            key = (doc, kind, ref) if ref else (doc, kind, title)
            if key not in statutes or page > statutes[key][0]:
                statutes[key] = (page, title)
    for (doc, kind, ref), (page, title) in statutes.items():
        out.entry(doc, kind, page, title, ref=None if ref == title else ref)
    return len(statutes)


def add_notes(out: Writer, corpus: Path) -> int:
    records, seen = [], set()
    for line in (corpus / "manifest.jsonl").open(encoding="utf-8"):
        record = json.loads(line)
        path = record.get("local_path")
        if (path and path not in seen and record["source"] not in ("pist_tn", "jort_tn")
                and (corpus / path).is_file()):
            seen.add(path)
            records.append(record)
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        extracted = pool.map(lambda r: pdf_pages(corpus / r["local_path"]), records)
        for record, pages in zip(records, extracted):
            path, title = record["local_path"], note_title(record)
            sample = title + " ".join(pages[:2])
            lang = record.get("lang") or ("ar" if len(ARABIC.findall(sample)) > len(sample) / 4 else "fr")
            year = re.search(r"\b(?:19[5-9]|20[0-3])\d\b", title) or re.match(r"\d{4}", record.get("date") or "")
            doc = out.doc("doc-" + hashlib.sha256(path.encode()).hexdigest()[:16], record["source"], lang,
                          int(year[0]) if year else None, title, f"corpus/{path}", record.get("url"))
            for page, body in enumerate(pages or [""], 1):
                out.entry(doc, "page", page, title, body)
    return len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--segments", type=Path, required=True, help="the live segments_fr_clean.vN.jsonl")
    parser.add_argument("--pdfs", type=Path, default=ROOT.parents[1] / "jort-pdfs" / "journal-officiel")
    parser.add_argument("--markdown", type=Path, default=ROOT / "dataset2" / "journal-officiel")
    parser.add_argument("--corpus", type=Path, default=ROOT / "tunisian_legal_corpus")
    parser.add_argument("--output", type=Path, default=ROOT / "dataset2/derived/library/library.sqlite")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(".sqlite.partial")
    partial.unlink(missing_ok=True)
    out = Writer(partial)
    issues = add_gazettes(out, args.pdfs, args.markdown)
    print(f"{len(issues)} JORT issues", flush=True)
    print(f"{add_statutes(out, args.segments, issues)} statutes", flush=True)
    print(f"{add_notes(out, args.corpus)} other PDFs", flush=True)
    out.db.execute("INSERT INTO fts(fts) VALUES ('optimize')")
    out.db.commit()
    out.db.close()
    partial.replace(args.output)
    print(f"{args.output} ({args.output.stat().st_size / 1e9:.2f} GB)")


if __name__ == "__main__":
    main()
