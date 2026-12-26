#!/usr/bin/env python3
"""Fill dataset2/journal-officiel gaps from pist.tn JORT PDFs.

PIST.TN serves official JORT issue PDFs at deterministic URLs:
    https://www.pist.tn/jort/{year}/{year}F/Jo{issue:03d}{year}.pdf  (fr)
    https://www.pist.tn/jort/{year}/{year}A/Ja{issue:03d}{year}.pdf  (ar)

Usage:
    python3 pist_fill.py plan                 # diff report only
    python3 pist_fill.py fetch [fr|ar|both]   # download + convert missing
    python3 pist_fill.py fetch ar --years 1957-2003

PDFs are converted to the pipeline's markdown shape:
    <!-- page:N -->\n<page text>\n\n<!-- page:N+1 --> ...
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JO = ROOT / "journal-officiel"
PIST_DIR = ROOT / "pist_tn"
# New French issues wait here for a check; only a dataset build takes them further.
INCOMING = PIST_DIR / "incoming"
UA = {"User-Agent": "tunisian-legal-corpus/0.1 (legal research archive)"}

ARABIC = re.compile(r"[\u0600-\u06FF]")


def load_pist_issues():
    """(lang, year, issue) -> url, from catalog issues.jsonl files."""
    out = {}
    for path in [PIST_DIR / "issues.jsonl",
                 ROOT / "pist_tn_laws" / "issues.jsonl"]:
        if not path.exists():
            continue
        for line in path.open():
            try:
                iss = json.loads(line)
            except json.JSONDecodeError:
                continue
            key = (iss["lang"], iss["year"], iss["issue"].zfill(3))
            out[key] = iss["url"]
    return out


def load_local():
    """(lang, year) -> set of 3-digit issues present locally."""
    inv = {}
    for lang in ("fr", "ar"):
        for ydir in (JO / lang).glob("*"):
            if ydir.is_dir():
                inv[(lang, ydir.name)] = {
                    f.stem.zfill(3) for f in ydir.glob("*.md")}
    for f in INCOMING.glob("fr/*/*.md"):
        inv.setdefault(("fr", f.parent.name), set()).add(f.stem.zfill(3))
    return inv


def is_arabic_md(path: Path) -> bool:
    try:
        head = path.read_text(errors="ignore")[:3000]
    except OSError:
        return False
    return len(ARABIC.findall(head)) > 30


def target(lang: str, year: str, issue: str) -> Path:
    return (INCOMING if lang == "fr" else JO) / lang / year / f"{issue}.md"


def wrong_language(lang: str, text: str) -> bool:
    arabic = len(ARABIC.findall(text))
    latin = len(re.findall(r"[A-Za-zÀ-ÿ]", text))
    return arabic > latin if lang == "fr" else latin > arabic


def plan(pist, local):
    rows = []
    for (lang, year, issue), url in sorted(pist.items()):
        have = issue in local.get((lang, year), set())
        status = "have" if have else "missing"
        mislabeled = False
        if have and lang == "fr":
            p = JO / "fr" / year / f"{issue}.md"
            if p.exists() and is_arabic_md(p):
                status, mislabeled = "mislabeled-ar", True
        rows.append((lang, year, issue, status, url, mislabeled))
    from collections import Counter
    c = Counter((r[0], r[3]) for r in rows)
    for (lang, st), n in sorted(c.items()):
        print(f"{lang:3} {st:14} {n}")
    missing = [r for r in rows if r[3] in ("missing", "mislabeled-ar")]
    print(f"\ntotal to fetch: {len(missing)}")
    for lang in ("fr", "ar"):
        years = sorted({r[1] for r in missing if r[0] == lang},
                       key=int)
        print(f"  {lang}: years {years[0] if years else '-'}.."
              f"{years[-1] if years else '-'} ({len(years)} years)")
    return rows


def http_get(url: str, timeout: int = 60) -> bytes | None:
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            return data if data[:5] == b"%PDF-" else None
    except Exception:
        return None


def pdf_to_md(pdf_path: Path) -> str:
    """pdftotext whole doc; \\f page breaks -> '<!-- page:N -->' markdown."""
    txt = subprocess.run(["pdftotext", str(pdf_path), "-"],
                         capture_output=True, text=True).stdout
    pages = txt.split("\f")
    parts = []
    for i, page in enumerate(pages, 1):
        body = page.replace("\x0c", "").strip("\n")
        if not body.strip():
            continue
        parts.append(f"<!-- page:{i} -->\n{body}\n")
    return "\n".join(parts)


TESS_LANG = {"fr": "fra", "ar": "ara"}


def ocr_pdf_to_md(pdf_path: Path, lang: str) -> str:
    """Scanned PDF -> markdown via pdftoppm + tesseract."""
    tess = TESS_LANG.get(lang, "eng")
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(
            ["pdftoppm", "-r", "200", "-gray", "-png", str(pdf_path),
             f"{td}/p"], capture_output=True)
        imgs = sorted(Path(td).glob("p-*.png"))
        parts = []
        for i, img in enumerate(imgs, 1):
            r = subprocess.run(
                ["tesseract", str(img), "stdout", "-l", tess,
                 "--psm", "3"], capture_output=True, text=True)
            body = r.stdout.strip("\n")
            if body.strip():
                parts.append(f"<!-- page:{i} -->\n{body}\n")
        return "\n".join(parts)


MISS_LOG = PIST_DIR / "fetch_misses.jsonl"
_miss_lock = __import__("threading").Lock()


def _log_miss(lang, year, issue, url, reason):
    with _miss_lock, MISS_LOG.open("a") as f:
        f.write(json.dumps({"lang": lang, "year": year, "issue": issue,
                            "url": url, "reason": reason}) + "\n")


def _fetch_one(item):
    lang, year, issue, status, url, _ = item
    out_md = target(lang, year, issue)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
        tmp = Path(tf.name)
    try:
        data = http_get(url)
        time.sleep(0.3)
        if data is None:
            _log_miss(lang, year, issue, url, "404")
            return ("miss", f"{lang} {year}/{issue} 404")
        tmp.write_bytes(data)
        md = pdf_to_md(tmp)
        if len(md.strip()) < 200:
            _log_miss(lang, year, issue, url, "scan")
            return ("miss", f"{lang} {year}/{issue} empty")
        if wrong_language(lang, md):
            _log_miss(lang, year, issue, url, "wrong language")
            return ("miss", f"{lang} {year}/{issue} wrong language")
        out_md.write_text(md)
        return ("ok", f"{lang} {year}/{issue}")
    finally:
        tmp.unlink(missing_ok=True)


def fetch(rows, lang_filter, years, limit, delay, workers=4):
    todo = [r for r in rows
            if r[3] in ("missing", "mislabeled-ar")
            and (lang_filter in ("both", r[0]))
            and (not years or r[1] in years)]
    if limit:
        todo = todo[:limit]
    print(f"fetching {len(todo)} issues with {workers} workers")
    from concurrent.futures import ThreadPoolExecutor
    ok = miss = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, (st, msg) in enumerate(ex.map(_fetch_one, todo), 1):
            if st == "ok":
                ok += 1
            else:
                miss += 1
                print(f"  [{i}/{len(todo)}] MISS {msg}")
            if i % 100 == 0:
                print(f"  [{i}/{len(todo)}] ok={ok} miss={miss}")
    print(f"done: ok={ok} miss={miss}")


def ocr_misses(lang_filter="both", workers=4, limit=None):
    """OCR pass for 'scan' misses logged by fetch."""
    misses = []
    if MISS_LOG.exists():
        for line in MISS_LOG.open():
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            if m["reason"] == "scan" and lang_filter in ("both", m["lang"]):
                misses.append(m)
    # dedupe
    seen, todo = set(), []
    for m in misses:
        k = (m["lang"], m["year"], m["issue"])
        if k not in seen:
            seen.add(k)
            todo.append(m)
    if limit:
        todo = todo[:limit]
    print(f"OCR pass: {len(todo)} scanned issues")

    def _one(m):
        lang, year, issue, url = m["lang"], m["year"], m["issue"], m["url"]
        out_md = target(lang, year, issue)
        if out_md.exists():
            return ("skip", f"{lang} {year}/{issue} exists")
        out_md.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tmp = Path(tf.name)
        try:
            data = http_get(url)
            if data is None:
                return ("miss", f"{lang} {year}/{issue} 404")
            tmp.write_bytes(data)
            md = ocr_pdf_to_md(tmp, lang)
            if len(md.strip()) < 200:
                return ("miss", f"{lang} {year}/{issue} ocr-empty")
            if wrong_language(lang, md):
                return ("miss", f"{lang} {year}/{issue} wrong language")
            out_md.write_text(md)
            return ("ok", f"{lang} {year}/{issue}")
        finally:
            tmp.unlink(missing_ok=True)

    from concurrent.futures import ThreadPoolExecutor
    ok = miss = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, (st, msg) in enumerate(ex.map(_one, todo), 1):
            if st == "ok":
                ok += 1
            elif st == "miss":
                miss += 1
                print(f"  [{i}/{len(todo)}] MISS {msg}")
            if i % 20 == 0:
                print(f"  [{i}/{len(todo)}] ok={ok} miss={miss}")
    print(f"OCR done: ok={ok} miss={miss}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "fetch", "ocr"])
    ap.add_argument("lang", nargs="?", default="both",
                    choices=["fr", "ar", "both"])
    ap.add_argument("--years", help="e.g. 1957-2003 or 2018,2020")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--delay", type=float, default=0.4)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    pist = load_pist_issues()
    local = load_local()
    print(f"pist issues: {len(pist)}; local fr/ar year-dirs: "
          f"{len(local)}")
    rows = plan(pist, local)
    if args.mode == "ocr":
        ocr_misses(args.lang, args.workers, args.limit)
    elif args.mode == "fetch":
        years = None
        if args.years:
            if "-" in args.years:
                a, b = args.years.split("-", 1)
                years = {f"{y:04d}" for y in range(int(a), int(b) + 1)}
            else:
                years = {y.zfill(4) for y in args.years.split(",")}
        fetch(rows, args.lang, years, args.limit, args.delay, args.workers)


if __name__ == "__main__":
    sys.exit(main())
