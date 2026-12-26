#!/usr/bin/env python3
"""Fetch French gazettes that are missing or filed in Arabic, from pist.tn.

Writes only to pist_tn/fr_candidates/: <year>/<issue>.pdf, .md and report.jsonl.
Nothing under journal-officiel/ changes. A file is accepted when its text is
mostly French and its own masthead carries the expected issue number and year.

    ../backend/venv/bin/python pist_recover.py          # download and check
    ../backend/venv/bin/python pist_recover.py ocr      # read the ones without usable text
    ../backend/venv/bin/python pist_recover.py overlay DIR   # accepted issues as input for segmentation.py --root DIR
    python3 pist_recover.py merge OLD.jsonl NEW.jsonl OUT.jsonl   # NEW replaces OLD's records of the same issues
"""
import collections
import concurrent.futures as cf
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JO, OUT = ROOT / "journal-officiel" / "fr", ROOT / "pist_tn" / "fr_candidates"
ARABIC, LATIN = re.compile(r"[\u0600-\u06ff]"), re.compile(r"[A-Za-zÀ-ÿ]")
MAX_BYTES = 60_000_000
# OCR misreads the masthead number. The printed dates (9 and 23 August, 10 September
# 1957) fit these numbers in a gazette published every Tuesday and Friday.
CONFIRMED_BY_DATE = {("1957", "005"), ("1957", "009"), ("1957", "014")}


def is_arabic(text: str) -> bool:
    return len(ARABIC.findall(text)) > len(LATIN.findall(text))


# A PDF breaks lines anywhere. Only these openings start a new paragraph; an act
# heading has a capital, a law cited mid-sentence ("loi n° 2005-60") does not.
OPENING = re.compile(
    r"\W{0,3}(?:(?:Loi|LOI|D[ée]cret|D[EÉ]CRET|Arr[êe]t[ée]|ARR[ÊE]T[ÉE]|D[ée]cision|Circulaire|Avis|AVIS)\b"
    r"|Art(?:icle|\.)|ARTICLE|Vu\b|Sur (?:la )?proposition|Apr[èe]s avis|Au nom du peuple|D[ée]cr[èe]te|Arr[êe]te(?:nt)?\s*:"
    r"|Chapitre|CHAPITRE|Titre|TITRE|Section|SECTION|Tunis,? le|Le Pr[ée]sident|Le ministre|Le Chef|Par (?:d[ée]cret|arr[êe]t[ée])"
    r"|<!--|[-–•*]\s|\d{1,2}\s*[-)°]|[a-z]\s?\))")


PAGE_HEADER = re.compile(
    r"\W*(?:N\s*°\s*\d+|Page\s+\d+|(?:N\s*°\s*\d+\s*)?Journal Officiel de la R[ée]publique Tunisienne\b.{0,60}\d{4}(?:\s*Page\s*\d+)?)\W*", re.I)
OWN_NUMBER = re.compile(r"(\W{0,3}(?:Loi|D[ée]cret-loi|D[ée]cret)\s+n\s*°\s*)(\d\d)\s*[-.]\s*(\d+)(\s+du\s+\d.{0,20}?19(\d\d)\b)", re.I)


def own_number(match: re.Match, issue_year: str) -> str:
    """OCR misreads "57-36" as "47-36" or "57.36". An act is printed in its year or the next,
    so take the year of its date, else of its number, whichever fits this gazette."""
    fits = {issue_year[2:], f"{int(issue_year) - 1}"[2:]}
    year = next((y for y in (match[5], match[2]) if y in fits), issue_year[2:])
    return f"{match[1]}{year}-{match[3]}{match[4]}"


def reflow(text: str, issue_year: str) -> str:
    paragraphs, open_line = [], False
    for line in text.splitlines():
        line = line.strip()
        if PAGE_HEADER.fullmatch(line):
            continue
        if not line:
            open_line = open_line and not paragraphs[-1].endswith((".", ":", ";"))
            continue
        # "Décret" after "du", "au", "le"… continues a sentence even with a capital.
        cited = open_line and re.search(r"\b(?:du|de|la|le|les|des|au|aux|et|par|ou|dudit|ledit|audit)$", paragraphs[-1])
        if open_line and (cited or not OPENING.match(line)) and not line.startswith("<!--"):
            joined = paragraphs[-1]
            paragraphs[-1] = joined[:-1] + line if re.search(r"[a-zà-ÿ]-$", joined) and line[0].islower() else f"{joined} {line}"
        else:
            paragraphs.append(line)
        open_line = not line.startswith("<!--") and not paragraphs[-1].endswith((".", ":", ";"))
    return "\n\n".join(OWN_NUMBER.sub(lambda m: own_number(m, issue_year), p) if OWN_NUMBER.match(p) else p for p in paragraphs) + "\n"


def overlay(target: Path) -> None:
    for line in (OUT / "report.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["status"].startswith("accepted"):
            path = target / "journal-officiel" / "fr" / row["year"] / f"{row['issue']}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(reflow((OUT / row["year"] / f"{row['issue']}.md").read_text(encoding="utf-8"), row["year"]), encoding="utf-8")


def merge(old: Path, new: Path, output: Path) -> None:
    lines = new.read_bytes().splitlines(keepends=True)
    replaced = {json.loads(line)["source_path"].encode() for line in lines}
    source = re.compile(rb'"source_path": ?"([^"]+)"')
    kept = dropped = 0
    with old.open("rb") as inp, output.open("xb") as out:
        for line in inp:
            if source.search(line)[1] in replaced:
                dropped += 1
                continue
            out.write(line)
            kept += 1
        out.writelines(lines)
    print(json.dumps({"kept": kept, "replaced": dropped, "added": len(lines), "issues": len(replaced)}))


def pdf_url(year: str, issue: str) -> str:
    """File names use a two-digit year before 2000: Jo05959.pdf, Jo0842018.pdf."""
    return f"https://www.pist.tn/jort/{year}/{year}F/Jo{issue}{year if int(year) >= 2000 else year[2:]}.pdf"


def wanted() -> dict[tuple[str, str], str]:
    out = {}
    for folder in sorted(JO.iterdir()):
        numbers = set()
        for path in folder.glob("*.md"):
            if path.stem.isdigit():
                numbers.add(int(path.stem))
            if is_arabic(path.read_text(encoding="utf-8", errors="replace")[:6000]):
                out[folder.name, path.stem] = "arabic"
        for number in set(range(1, max(numbers, default=0))) - numbers:
            out[folder.name, f"{number:03d}"] = "missing"
    return out


def masthead_matches(text: str, year: str, issue: str) -> bool:
    """The issue number after "N°" and the year, near a page header."""
    flat = " ".join(text.split())
    number = re.search(rf"\bN\s*[°ºo'*\"]{{0,2}}\s*0*{int(issue)}\b", flat)
    return bool(number) and year in flat


def fetch(key: tuple[str, str], why: str) -> dict:
    import pymupdf

    year, issue = key
    row = {"year": year, "issue": issue, "why": why, "url": pdf_url(year, issue)}
    try:
        request = urllib.request.Request(row["url"], headers={"User-Agent": "tunisian-legal-corpus/0.1"})
        with urllib.request.urlopen(request, timeout=40) as response:
            data = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        return {**row, "status": f"http {error.code}"}
    except OSError as error:
        return {**row, "status": type(error).__name__}
    if not data.startswith(b"%PDF-") or len(data) > MAX_BYTES:
        return {**row, "status": "not a usable PDF"}
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            pages = [page.get_text() for page in document]
    except Exception as error:
        return {**row, "status": f"unreadable: {type(error).__name__}"}
    text = "\n".join(pages)
    row |= {"pages": len(pages), "chars": len(text)}
    if len(text) < 200 * len(pages):
        status = "scan without text"
    elif is_arabic(text):
        status = "arabic"
    elif not masthead_matches(text, year, issue):
        status = "issue number not confirmed"
    else:
        status = "accepted"
    if status != "arabic":
        folder = OUT / year
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{issue}.pdf").write_bytes(data)
        if status == "accepted":
            (folder / f"{issue}.md").write_text(
                "\n".join(f"<!-- page:{n} -->\n{page.strip()}\n" for n, page in enumerate(pages, 1)), encoding="utf-8")
    return {**row, "status": status}


def ocr_page(pdf: Path, number: int) -> str:
    import pymupdf

    with pymupdf.open(pdf) as document:
        image = document[number].get_pixmap(dpi=250, colorspace=pymupdf.csGRAY).tobytes("png")
    return subprocess.run(["tesseract", "-", "-", "-l", "fra", "--psm", "1"], input=image, capture_output=True,
                          timeout=120, check=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout.decode()


def ocr() -> None:
    import pymupdf

    report = OUT / "report.jsonl"
    rows = [json.loads(line) for line in report.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        if row["status"] not in ("scan without text", "issue number not confirmed"):
            continue
        pdf = OUT / row["year"] / f"{row['issue']}.pdf"
        with pymupdf.open(pdf) as document:
            count = len(document)
        with cf.ProcessPoolExecutor(4) as pool:
            pages = list(pool.map(ocr_page, [pdf] * count, range(count)))
        text = "\n".join(pages)
        if len(text) > 500 * count and not is_arabic(text) and (
                (row["year"], row["issue"]) in CONFIRMED_BY_DATE or masthead_matches(text, row["year"], row["issue"])):
            row["status"] = "accepted by OCR"
            pdf.with_suffix(".md").write_text(
                "\n".join(f"<!-- page:{n} -->\n{page.strip()}\n" for n, page in enumerate(pages, 1)), encoding="utf-8")
        else:
            row["status"] = f"OCR refused ({len(text)} chars, {count} pages)"
        print(row["year"], row["issue"], row["status"], flush=True)
        report.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def main() -> None:
    if sys.argv[1:] == ["ocr"]:
        return ocr()
    if sys.argv[1:2] == ["merge"]:
        return merge(*map(Path, sys.argv[2:5]))
    if sys.argv[1:2] == ["overlay"]:
        return overlay(Path(sys.argv[2]))
    assert pdf_url("1959", "059").endswith("/1959F/Jo05959.pdf") and pdf_url("2018", "084").endswith("Jo0842018.pdf")
    todo = wanted()
    OUT.mkdir(parents=True, exist_ok=True)
    with cf.ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda item: fetch(*item), todo.items()))
    (OUT / "report.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    for (why, status), n in sorted(collections.Counter((r["why"], r["status"]) for r in rows).items()):
        print(why, status, n, [f"{r['year']}/{r['issue']}" for r in rows if (r["why"], r["status"]) == (why, status)][:12])


if __name__ == "__main__":
    sys.exit(main())
